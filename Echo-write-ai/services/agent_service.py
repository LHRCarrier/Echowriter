"""
Agent chat service — streaming multi-turn conversation with LLM.

Single entry point: chat() handles both new messages and
tool continuations. The orchestrator detects the phase from history.
"""

from config import config
from agent.orchestrator import AgentOrchestrator
from agent.context import AgentContext, ContextConfig
from agent.providers import OpenAIProvider
from agent.retry.backoff import RetryConfig


class AgentService:
    """Multi-turn chat agent. Stateless — each call creates a fresh context."""

    def __init__(self):
        self._orchestrator = AgentOrchestrator(
            provider=OpenAIProvider(),
            retry_config=RetryConfig(max_retries=3, base_delay=1.0, time_budget=120.0),
            context_config=ContextConfig(max_turns=20, max_article_chars=8000),
        )

    def chat(self, article: dict, message: str, history: list,
             skill_name: str = None, api_key: str = None,
             base_url: str = None, model: str = None):
        """Generator: yields SSE event dicts for the agent conversation.

        Handles both initial chat and post-tool continuation in a single
        method. The orchestrator detects the phase from history.
        """
        ctx = AgentContext(
            article=article,
            message=message or "",
            history=history or [],
            skill_name=skill_name,
            api_key=api_key or config.OPENAI_API_KEY,
            base_url=base_url or config.OPENAI_BASE_URL,
            model=model or config.OPENAI_MODEL,
        )
        yield from self._orchestrator.run(ctx)


agent_service = AgentService()
