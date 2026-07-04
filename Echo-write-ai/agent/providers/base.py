"""
Abstract LLM provider interface.

Each backend (OpenAI, Anthropic, local model) implements this interface,
encapsulating request building, HTTP calling, and SSE parsing as a unit.
"""

from abc import ABC, abstractmethod
from typing import Generator, Dict, Any, List, Optional


class LLMProvider(ABC):
    """Abstract interface for LLM backends."""

    @abstractmethod
    def chat_stream(
        self,
        messages: List[Dict[str, str]],
        model: str,
        api_key: str,
        base_url: str,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        tools: Optional[List[Dict]] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """
        Make a streaming chat completion request.

        Returns a generator yielding parsed chunks like:
            {"content": "Hello"} or {"tool_calls": [...]}

        Raises ProviderError on non-200 responses.
        """
        ...

    @abstractmethod
    def chat_sync(
        self,
        messages: List[Dict[str, str]],
        model: str,
        api_key: str,
        base_url: str,
        temperature: float = 0.3,
        max_tokens: int = 50,
    ) -> str:
        """Non-streaming chat completion. Returns response text."""
        ...

    @abstractmethod
    def validate_connection(self, api_key: str, base_url: str, model: str) -> bool:
        """Quick connectivity check."""
        ...
