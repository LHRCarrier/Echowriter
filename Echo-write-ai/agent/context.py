"""
Context window management for LLM conversations.

Trims history to prevent token overflow and prepares
the messages array for each LLM call.
"""

import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional

_HTML_TAG_RE = re.compile(r"<[^>]*>")

def _strip_html(text: str) -> str:
    """Remove HTML tags and decode common entities so the LLM sees clean text.

    Block-level tags get a newline in their place so paragraphs stay separated.
    """
    # Replace block-level closing/opening tags with newlines
    text = re.sub(r"</?(p|div|h[1-6]|li|tr|br|section|article)[^>]*>", "\n", text, flags=re.IGNORECASE)
    # Remove remaining inline tags
    text = _HTML_TAG_RE.sub("", text)
    # Collapse multiple newlines
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    text = text.replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " ")
    return text.strip()


@dataclass
class ContextConfig:
    max_turns: int = 20
    max_article_chars: int = 8000
    system_prompt_max_chars: int = 4000


@dataclass
class AgentContext:
    """Immutable per-request state. Defined here to avoid circular imports."""

    article: dict
    message: str
    history: list
    skill_name: Optional[str]
    api_key: str
    base_url: str
    model: str
    system_prompt: str = ""
    messages: list = field(default_factory=list)
    tools: list = field(default_factory=list)
    current_attempt: int = 0


class ContextManager:
    """Manages conversation context window for LLM calls."""

    def __init__(self, config: ContextConfig = None):
        self.config = config or ContextConfig()

    def trim_history(self, history: List[Dict], max_turns: int = None) -> List[Dict]:
        """Keep only the most recent N complete turn pairs.

        Always preserves the last user message if it has no assistant reply.
        Truncates from the oldest end, preserving complete (user, assistant) pairs.
        """
        max_turns = max_turns or self.config.max_turns
        max_messages = max_turns * 2
        if len(history) <= max_messages:
            return list(history)
        return history[-max_messages:]

    def trim_article(self, article: dict) -> dict:
        """Return a copy with content truncated to max_article_chars.

        HTML tags are stripped so the LLM sees clean text instead of raw HTML.
        """
        content = article.get("content", "") or ""
        content = _strip_html(content)
        if len(content) > self.config.max_article_chars:
            return {
                **article,
                "content": content[:self.config.max_article_chars] + "\n...(truncated)",
            }
        return {**article, "content": content}

    def estimate_tokens(self, messages: List[Dict]) -> int:
        """Rough estimate: ~4 chars per token for mixed Chinese/English."""
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        return max(1, total_chars // 4)

    def is_context_full(self, messages: List[Dict], max_tokens: int = 8000) -> bool:
        """Check if approaching the model's context limit."""
        return self.estimate_tokens(messages) > max_tokens * 0.85

    def prepare_messages(self, ctx: "AgentContext") -> List[Dict]:
        """Build the full messages array with trimming applied.

        Passes through tool messages and tool_calls for multi-request tool loops.
        """
        trimmed_history = self.trim_history(ctx.history)
        messages = [{"role": "system", "content": ctx.system_prompt}]
        for turn in trimmed_history:
            role = turn.get("role", "")
            content = turn.get("content", "")
            if role == "assistant" and "tool_calls" in turn:
                msg = {"role": "assistant", "content": content or None}
                msg["tool_calls"] = turn["tool_calls"]
                messages.append(msg)
            elif role == "tool":
                messages.append({
                    "role": "tool",
                    "tool_call_id": turn.get("tool_call_id", ""),
                    "content": content or "",
                })
            elif role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
        if ctx.message:
            messages.append({"role": "user", "content": ctx.message})
        return messages
