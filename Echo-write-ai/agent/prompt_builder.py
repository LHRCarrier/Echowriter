"""
System prompt builder for the AI agent.

Uses a composable SectionBuilder pattern: each section is an independent
pure function, making prompts easy to test, modify, and extend.

The build_system_prompt() shim preserves backward compatibility.
"""

from dataclasses import dataclass, field
from typing import List, Optional

MAX_ARTICLE_CHARS = 8000


@dataclass
class PromptSection:
    name: str
    content: str
    priority: int = 0
    enabled: bool = True


class SectionBuilder:
    """Composable prompt builder. Sections are ordered by priority."""

    def __init__(self):
        self._sections: List[PromptSection] = []

    def add_section(self, section: PromptSection):
        for i, s in enumerate(self._sections):
            if s.name == section.name:
                self._sections[i] = section
                return
        self._sections.append(section)

    def remove_section(self, name: str):
        self._sections = [s for s in self._sections if s.name != name]

    def build(self) -> str:
        enabled = [s for s in self._sections if s.enabled]
        enabled.sort(key=lambda s: s.priority)
        return "\n\n".join(s.content for s in enabled)

    @classmethod
    def for_agent_chat(
        cls, article: dict, skill=None, tools_enabled: bool = False,
        max_article_chars: int = MAX_ARTICLE_CHARS,
    ) -> "SectionBuilder":
        builder = cls()
        builder.add_section(_identity_section())
        builder.add_section(_article_section(article, max_article_chars))
        if skill is not None:
            builder.add_section(_skill_section(skill))
        if tools_enabled:
            builder.add_section(_tools_section())
        builder.add_section(_rules_section())
        return builder


# Backward-compatible shim
def build_system_prompt(article: dict, skill=None, tools_enabled: bool = False) -> str:
    """Build the system prompt for the agent's LLM call.

    Signature and output format unchanged from the original implementation.
    """
    return SectionBuilder.for_agent_chat(article, skill, tools_enabled).build()


# --- Individual section builders ---

def _identity_section() -> PromptSection:
    return PromptSection(name="identity", priority=0, content=(
        "You are an AI writing assistant embedded in EchoWrite, a content management platform. "
        "You are helping the user with their article. You can discuss the article, suggest improvements, "
        "answer questions about the content, and help brainstorm ideas."
    ))


def _article_section(article: dict, max_chars: int = MAX_ARTICLE_CHARS) -> PromptSection:
    title = article.get("title", "") or "(无标题)"
    content = article.get("content", "") or ""
    if len(content) > max_chars:
        content = content[:max_chars] + "\n...(truncated)"
    return PromptSection(name="article", priority=1, content=(
        "## Current Article\n"
        f"Title: {title}\n"
        "Content:\n"
        f"{content}"
    ))


def _skill_section(skill) -> PromptSection:
    return PromptSection(name="skill", priority=2, content=(
        f"## Active Skill: {skill.label}\n"
        f"{skill.system_prompt}"
    ))


def _tools_section() -> PromptSection:
    return PromptSection(name="tools", priority=3, content=(
        "You have access to article editing tools. "
        "Use them when the user asks you to modify the article."
    ))


def _rules_section() -> PromptSection:
    return PromptSection(name="rules", priority=99, content=(
        "Keep responses concise and focused on the article. "
        "Use Markdown formatting when helpful. "
        "Reply in the same language as the user's message."
    ))
