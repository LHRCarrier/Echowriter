"""
Agent Orchestrator — server-side tool calling loop.

Manages the full conversation lifecycle: prepare context → call LLM →
execute backend tools → loop → yield frontend tools → pause → resume.

Replaces the old two-endpoint (chat + continue) pattern with a single
run() method that detects the phase from conversation history.
"""

import json
import logging
from typing import Generator

from openai import APIStatusError, APIConnectionError, APITimeoutError

from agent.events import TextEvent, ErrorEvent, DoneEvent, ToolCallEvent
from agent.context import AgentContext, ContextManager, ContextConfig
from agent.providers.base import LLMProvider
from agent.providers.openai_provider import ProviderError
from agent.retry.classifier import classify_error, ErrorCategory
from agent.retry.backoff import BackoffStrategy, RetryConfig
from agent.prompt_builder import SectionBuilder
from agent.skill_loader import load_skill
from agent.tools import get_agent_tools, split_tools, execute_backend_tool

logger = logging.getLogger(__name__)


class SkillNotFoundError(Exception):
    """Raised when a requested skill name is not found. Fatal — no retry."""

    def __init__(self, skill_name: str):
        super().__init__(f"Skill not found: {skill_name}")
        self.skill_name = skill_name


class AgentOrchestrator:
    """Coordinates a full agent conversation with server-side tool loop."""

    def __init__(
        self,
        provider: LLMProvider,
        retry_config: RetryConfig = None,
        context_config: ContextConfig = None,
    ):
        self.provider = provider
        self.retry_config = retry_config or RetryConfig()
        self.context_manager = ContextManager(context_config)

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run(self, ctx: AgentContext) -> Generator[dict, None, None]:
        """Main entry point. Yields SSE-compatible event dicts.

        Detects phase from conversation history:
        - New chat: history ends with user message → build prompt, enable tools
        - Continuation: history ends with tool results → no tools, text only

        Implements a server-side tool loop: backend tools execute immediately
        within the loop; frontend tools pause the stream for the client.
        """
        has_tool_results = ctx.history and ctx.history[-1].get("role") == "tool"

        if has_tool_results:
            self._prepare_continuation(ctx)
        else:
            try:
                self._prepare_context(ctx)
            except SkillNotFoundError as e:
                yield ErrorEvent(
                    message=str(e), retryable=False, code="skill_not_found",
                ).to_dict()
                yield DoneEvent().to_dict()
                return

        yield from self._run_loop(ctx)

    # ------------------------------------------------------------------
    # Internal: context preparation
    # ------------------------------------------------------------------

    def _prepare_context(self, ctx: AgentContext):
        """Build system prompt + messages with tools enabled."""
        skill = None
        if ctx.skill_name:
            skill = load_skill(ctx.skill_name)
            if skill is None:
                raise SkillNotFoundError(ctx.skill_name)

        trimmed = self.context_manager.trim_article(ctx.article)
        ctx.system_prompt = SectionBuilder.for_agent_chat(
            trimmed, skill, tools_enabled=True,
        ).build()
        ctx.messages = self.context_manager.prepare_messages(ctx)
        ctx.tools = get_agent_tools(enabled=True)

    def _prepare_continuation(self, ctx: AgentContext):
        """Build messages from history without tools (post-tool confirmation)."""
        trimmed = self.context_manager.trim_article(ctx.article)
        ctx.system_prompt = SectionBuilder.for_agent_chat(
            trimmed, skill=None, tools_enabled=False,
        ).build()
        ctx.messages = self.context_manager.prepare_messages(ctx)
        ctx.tools = None

    # ------------------------------------------------------------------
    # Internal: LLM calling loop with retry + tool handling
    # ------------------------------------------------------------------

    def _run_loop(self, ctx: AgentContext) -> Generator[dict, None, None]:
        """Call LLM in a loop, handling backend tools transparently.

        Backend tools execute immediately and the loop continues.
        Frontend tools are yielded to the client and the loop pauses.
        """
        backoff = BackoffStrategy(self.retry_config)

        while True:
            try:
                for chunk in self.provider.chat_stream(
                    messages=ctx.messages,
                    model=ctx.model,
                    api_key=ctx.api_key,
                    base_url=ctx.base_url,
                    tools=ctx.tools,
                ):
                    tool_calls = chunk.get("tool_calls")
                    if tool_calls:
                        backend, frontend = split_tools(tool_calls)

                        if backend:
                            self._append_tool_messages(ctx, backend)

                        if frontend:
                            yield ToolCallEvent(tool_calls=frontend).to_dict()
                            yield DoneEvent().to_dict()
                            return

                        # All backend tools: append results, loop again
                        break

                    content = chunk.get("content", "")
                    if content:
                        yield TextEvent(content=content).to_dict()

                else:
                    # Stream completed naturally (finish_reason = stop)
                    yield DoneEvent().to_dict()
                    return

            except (ProviderError, APIStatusError, APIConnectionError, APITimeoutError) as e:
                status_code = getattr(e, "status_code", None)
                category = classify_error(status_code=status_code, exception=e)

                if category == ErrorCategory.FATAL:
                    yield ErrorEvent(
                        message=f"Request failed: {e}", retryable=False, code="fatal",
                    ).to_dict()
                    yield DoneEvent().to_dict()
                    return

                if not backoff.should_retry():
                    yield ErrorEvent(
                        message=f"Request failed after {backoff.attempt} retries: {e}",
                        retryable=False, code="max_retries",
                    ).to_dict()
                    yield DoneEvent().to_dict()
                    return

                ctx.current_attempt = backoff.attempt + 1
                logger.warning(
                    f"[Orchestrator] Retry {ctx.current_attempt}/{self.retry_config.max_retries}: {e}"
                )
                yield ErrorEvent(
                    message=f"Connection interrupted, retrying... (attempt {ctx.current_attempt})",
                    retryable=True, code="retry",
                ).to_dict()
                backoff.wait()

            except Exception as e:
                category = classify_error(exception=e)

                if category == ErrorCategory.FATAL:
                    yield ErrorEvent(
                        message=str(e), retryable=False, code="fatal",
                    ).to_dict()
                    yield DoneEvent().to_dict()
                    return

                if not backoff.should_retry():
                    yield ErrorEvent(
                        message=f"Request failed after {backoff.attempt} retries: {e}",
                        retryable=False, code="max_retries",
                    ).to_dict()
                    yield DoneEvent().to_dict()
                    return

                ctx.current_attempt = backoff.attempt + 1
                logger.warning(
                    f"[Orchestrator] Retry {ctx.current_attempt}/{self.retry_config.max_retries}: {e}"
                )
                yield ErrorEvent(
                    message=f"Connection interrupted, retrying... (attempt {ctx.current_attempt})",
                    retryable=True, code="retry",
                ).to_dict()
                backoff.wait()

    # ------------------------------------------------------------------
    # Internal: backend tool execution
    # ------------------------------------------------------------------

    def _append_tool_messages(self, ctx: AgentContext, tool_calls: list):
        """Execute backend tools and append assistant + tool messages to ctx."""
        # Build assistant tool_call message
        assistant_msg = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": tc["call_id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                    },
                }
                for tc in tool_calls
            ],
        }
        ctx.messages.append(assistant_msg)

        # Execute each tool and append result
        for tc in tool_calls:
            result = execute_backend_tool(tc["name"], tc["arguments"])
            ctx.messages.append({
                "role": "tool",
                "tool_call_id": tc["call_id"],
                "content": result,
            })
