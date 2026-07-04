"""
OpenAI-compatible API adapter using the official OpenAI SDK.

Replaces raw requests + manual SSE parsing with typed SDK client.
"""

import json
from typing import Generator, Dict, Any, List, Optional

import httpx
from openai import OpenAI, APIStatusError, APIConnectionError, APITimeoutError

from agent.providers.base import LLMProvider


class ProviderError(Exception):
    """Raised on API errors. Carries status_code for retry classifier."""

    def __init__(self, message: str, status_code: int = None):
        super().__init__(message)
        self.status_code = status_code


class OpenAIProvider(LLMProvider):
    """OpenAI-compatible API adapter backed by the openai SDK."""

    def _build_client(self, api_key: str, base_url: str) -> OpenAI:
        http_client = httpx.Client(trust_env=False)
        return OpenAI(api_key=api_key, base_url=base_url, http_client=http_client)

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
        client = self._build_client(api_key, base_url)

        kwargs = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        if tools:
            kwargs["tools"] = tools

        try:
            response = client.chat.completions.create(**kwargs)
        except (APIStatusError, APIConnectionError, APITimeoutError) as e:
            status_code = getattr(e, "status_code", None)
            raise ProviderError(str(e), status_code=status_code) from e

        tool_calls_acc: Dict[int, dict] = {}

        try:
            for chunk in response:
                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta
                finish_reason = chunk.choices[0].finish_reason

                if delta and delta.content:
                    yield {"content": delta.content}

                if delta and delta.tool_calls:
                    for tc in delta.tool_calls:
                        idx = tc.index
                        if idx not in tool_calls_acc:
                            tool_calls_acc[idx] = {
                                "id": "",
                                "name": "",
                                "arguments_str": "",
                            }
                        acc = tool_calls_acc[idx]
                        if tc.id:
                            acc["id"] = tc.id
                        fn = tc.function
                        if fn and fn.name:
                            acc["name"] = fn.name
                        if fn and fn.arguments:
                            acc["arguments_str"] += fn.arguments

                if finish_reason == "tool_calls" and tool_calls_acc:
                    resolved = []
                    for idx in sorted(tool_calls_acc.keys()):
                        acc = tool_calls_acc[idx]
                        try:
                            args = json.loads(acc["arguments_str"])
                        except json.JSONDecodeError:
                            args = {}
                        resolved.append({
                            "call_id": acc["id"],
                            "name": acc["name"],
                            "arguments": args,
                        })
                    yield {"tool_calls": resolved}

        except (APIStatusError, APIConnectionError, APITimeoutError) as e:
            raise ProviderError(
                str(e), status_code=getattr(e, "status_code", None),
            ) from e

    def chat_sync(
        self,
        messages: List[Dict[str, str]],
        model: str,
        api_key: str,
        base_url: str,
        temperature: float = 0.3,
        max_tokens: int = 50,
    ) -> str:
        client = self._build_client(api_key, base_url)

        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                stream=False,
            )
            return response.choices[0].message.content or ""
        except (APIStatusError, APIConnectionError, APITimeoutError) as e:
            raise ProviderError(
                str(e),
                status_code=getattr(e, "status_code", None),
            ) from e

    def validate_connection(self, api_key: str, base_url: str, model: str) -> bool:
        try:
            self.chat_sync(
                [{"role": "user", "content": "ping"}],
                model, api_key, base_url, max_tokens=1,
            )
            return True
        except Exception:
            return False
