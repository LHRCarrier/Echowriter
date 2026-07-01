"""
Agent chat service — streaming multi-turn conversation with LLM.
"""

import json
import re
import requests

from config import config
from agent.skill_loader import load_skill, Skill
from agent.prompt_builder import build_system_prompt


class AgentService:
    """Multi-turn chat agent. Stateless — each call creates a fresh Session."""

    def chat_stream(self, article: dict, message: str, history: list, skill_name: str = None):
        """Generator: yields event dicts {type, content} for SSE streaming."""
        skill = None
        if skill_name:
            skill = load_skill(skill_name)
            if skill is None:
                yield {"type": "error", "message": f"Skill not found: {skill_name}"}
                yield {"type": "done"}
                return

        system_prompt = build_system_prompt(article, skill, tools_enabled=False)

        messages = [{"role": "system", "content": system_prompt}]
        for turn in (history or []):
            role = turn.get("role", "")
            content = turn.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": message})

        try:
            url = f"{config.OPENAI_BASE_URL}/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {config.OPENAI_API_KEY}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": config.OPENAI_MODEL,
                "messages": messages,
                "max_tokens": 2048,
                "temperature": 0.7,
                "stream": True,
            }

            print(f"[AgentService] Calling LLM: model={config.OPENAI_MODEL}, messages={len(messages)}")

            stream_session = requests.Session()
            stream_session.trust_env = False
            response = stream_session.post(
                url,
                headers=headers,
                json=payload,
                timeout=600,
                proxies={"http": None, "https": None},
                stream=True,
            )

            print(f"[AgentService] LLM response status: {response.status_code}")

            if response.status_code == 200:
                for line in response.iter_lines(chunk_size=1024):
                    if line:
                        line = line.decode("utf-8").strip()
                        if line.startswith("data: "):
                            data = line[6:]
                            if data == "[DONE]":
                                break
                            try:
                                result = json.loads(data)
                                if "choices" in result and len(result["choices"]) > 0:
                                    delta = result["choices"][0].get("delta", {})
                                    content = delta.get("content", "")
                                    if content:
                                        yield {"type": "text", "content": content}
                            except json.JSONDecodeError:
                                continue
            else:
                yield {"type": "error", "message": f"LLM API error: status {response.status_code}"}

        except Exception as e:
            print(f"[AgentService] Error: {e}")
            yield {"type": "error", "message": f"Agent service error: {str(e)}"}

        yield {"type": "done"}


agent_service = AgentService()
