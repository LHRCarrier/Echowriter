"""
System prompt builder for the AI agent.
"""

from typing import Optional

MAX_ARTICLE_CHARS = 8000


def build_system_prompt(article: dict, skill=None, tools_enabled: bool = False) -> str:
    """Build the system prompt for the agent's LLM call."""

    title = article.get("title", "") or "(无标题)"
    content = article.get("content", "") or ""
    if len(content) > MAX_ARTICLE_CHARS:
        content = content[:MAX_ARTICLE_CHARS] + "\n...(truncated)"

    prompt = (
        "You are an AI writing assistant embedded in EchoWrite, a content management platform. "
        "You are helping the user with their article. You can discuss the article, suggest improvements, "
        "answer questions about the content, and help brainstorm ideas.\n"
        "\n"
        "## Current Article\n"
        f"Title: {title}\n"
        "Content:\n"
        f"{content}\n"
    )

    if skill is not None:
        prompt += (
            f"\n## Active Skill: {skill.label}\n"
            f"{skill.system_prompt}\n"
        )

    # Phase 2: tool availability note goes here when tools_enabled=True

    prompt += (
        "\nKeep responses concise and focused on the article. "
        "Use Markdown formatting when helpful. "
        "Reply in the same language as the user's message."
    )

    return prompt
