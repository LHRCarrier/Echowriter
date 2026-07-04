"""
Typed event definitions and EventBus for the Agent streaming pipeline.

Replaces raw dicts with structured dataclasses while maintaining
the exact same SSE wire format via to_dict().
"""

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Callable, List, Any


class EventType(Enum):
    TEXT = "text"
    ERROR = "error"
    DONE = "done"
    TOOL_CALL = "tool_call"


@dataclass
class AgentEvent:
    """Base event. to_dict() produces the SSE-compatible dict shape."""

    type: EventType

    def to_dict(self) -> dict:
        return {"type": self.type.value}

    def to_sse(self) -> str:
        return f"data: {json.dumps(self.to_dict(), ensure_ascii=False)}\n\n"


@dataclass
class TextEvent(AgentEvent):
    content: str = ""

    def __init__(self, content: str = ""):
        super().__init__(EventType.TEXT)
        self.content = content

    def to_dict(self) -> dict:
        return {"type": "text", "content": self.content}


@dataclass
class ErrorEvent(AgentEvent):
    message: str = ""
    retryable: bool = False
    code: str = ""

    def __init__(self, message: str = "", retryable: bool = False, code: str = ""):
        super().__init__(EventType.ERROR)
        self.message = message
        self.retryable = retryable
        self.code = code

    def to_dict(self) -> dict:
        d: dict = {"type": "error", "message": self.message}
        if self.retryable:
            d["retryable"] = True
        if self.code:
            d["code"] = self.code
        return d


@dataclass
class DoneEvent(AgentEvent):
    def __init__(self):
        super().__init__(EventType.DONE)


class ToolCallEvent:
    """A tool call request from the LLM. Not an AgentEvent subclass because
    its to_dict() shape is different — it carries a 'tools' array."""

    def __init__(self, tool_calls: list):
        self.tool_calls = tool_calls  # list of {name, call_id, arguments}

    def to_dict(self) -> dict:
        return {
            "type": "tool_call",
            "tools": [
                {
                    "name": tc["name"],
                    "call_id": tc["call_id"],
                    "arguments": tc["arguments"],
                }
                for tc in self.tool_calls
            ],
        }

    def to_sse(self) -> str:
        return f"data: {json.dumps(self.to_dict(), ensure_ascii=False)}\n\n"


# Middleware
MiddlewareFunc = Callable[["AgentEvent", Any], None]


class EventBus:
    """Dispatches events through an optional middleware chain.

    Middleware can observe, modify, or log events.
    Middleware exceptions are silently caught to avoid killing the stream.
    """

    def __init__(self):
        self._middlewares: List[MiddlewareFunc] = []

    def use(self, middleware: MiddlewareFunc):
        self._middlewares.append(middleware)

    def process(self, event: AgentEvent, context: Any = None) -> AgentEvent:
        for mw in self._middlewares:
            try:
                mw(event, context)
            except Exception:
                pass
        return event
