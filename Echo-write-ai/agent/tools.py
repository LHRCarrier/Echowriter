"""
Agent tool definitions — tools that the AI can call to edit the article.

Frontend tools: executed by the browser (modify editor DOM).
Backend tools: executed by Python (e.g. knowledge search) — infrastructure ready, none defined yet.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict, Any
from enum import Enum


class ToolCategory(Enum):
    EDIT = "edit"
    STRUCTURE = "structure"
    UTILITY = "utility"


class ExecutorType(Enum):
    FRONTEND = "frontend"
    BACKEND = "backend"


@dataclass
class ToolParam:
    name: str
    type: str  # JSON Schema: "string", "number", "boolean"
    description: str
    required: bool = True
    enum: Optional[List[str]] = None


@dataclass
class ToolMeta:
    """Complete metadata for an agent tool."""

    name: str
    label: str
    description: str
    category: ToolCategory
    executor: ExecutorType
    params: List[ToolParam] = field(default_factory=list)
    requires_confirmation: bool = False

    def to_openai_tool(self) -> dict:
        """Serialize to OpenAI function-calling format (SDK-compatible dict)."""
        properties = {}
        required = []
        for p in self.params:
            prop: dict = {"type": p.type, "description": p.description}
            if p.enum:
                prop["enum"] = p.enum
            properties[p.name] = prop
            if p.required:
                required.append(p.name)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }


_AGENT_TOOLS: List[ToolMeta] = [
    ToolMeta(
        name="update_title",
        label="修改标题",
        description="修改文章的标题。当用户要求改标题、优化标题、让标题更吸引人时使用此工具。",
        category=ToolCategory.EDIT,
        executor=ExecutorType.FRONTEND,
        params=[
            ToolParam("new_title", "string", "新的文章标题"),
        ],
        requires_confirmation=False,
    ),
    ToolMeta(
        name="replace_section",
        label="替换章节",
        description="替换文章中某个章节或段落的内容。优先使用 section_heading（如 '## 引言'）定位章节；若文章无 Markdown 标题，则使用 paragraph_index 按段落序号定位（从1开始计数）。当用户要求修改某一段、改写某个章节、调整某部分内容时使用此工具。",
        category=ToolCategory.EDIT,
        executor=ExecutorType.FRONTEND,
        params=[
            ToolParam("section_heading", "string", "要替换的章节标题（不含#号），例如 '引言'、'总结'。仅当文章有对应的 Markdown 标题时使用", required=False),
            ToolParam("new_content", "string", "替换后的新内容（Markdown 格式）"),
            ToolParam("paragraph_index", "number", "要替换的段落序号（从1开始）。仅当文章没有 Markdown 标题，需要按段落位置定位时使用", required=False),
        ],
        requires_confirmation=True,
    ),
    ToolMeta(
        name="append_content",
        label="追加内容",
        description="在文章末尾追加新的章节或段落。当用户要求在文章后面添加新内容、补充观点、增加章节时使用此工具。",
        category=ToolCategory.STRUCTURE,
        executor=ExecutorType.FRONTEND,
        params=[
            ToolParam("content", "string", "要追加的内容（Markdown 格式）"),
        ],
        requires_confirmation=False,
    ),
]

_TOOLS_BY_NAME = {t.name: t for t in _AGENT_TOOLS}


def get_agent_tools(enabled: bool = False) -> list:
    """Return OpenAI-format tool definitions for SDK calls."""
    if not enabled:
        return []
    return [t.to_openai_tool() for t in _AGENT_TOOLS]


def get_tool_by_name(name: str) -> Optional[ToolMeta]:
    """Look up a tool by name."""
    return _TOOLS_BY_NAME.get(name)


def split_tools(tool_calls: List[Dict[str, Any]]) -> Tuple[List[dict], List[dict]]:
    """Split resolved tool calls into (backend_calls, frontend_calls)."""
    backend = []
    frontend = []
    for tc in tool_calls:
        meta = get_tool_by_name(tc["name"])
        if meta and meta.executor == ExecutorType.BACKEND:
            backend.append(tc)
        else:
            frontend.append(tc)
    return backend, frontend


def execute_backend_tool(name: str, arguments: dict) -> str:
    """Execute a backend-side tool. Returns result string.

    Currently no backend tools are defined. When added (e.g. knowledge search),
    dispatch logic goes here.
    """
    meta = get_tool_by_name(name)
    if meta is None:
        return f"Error: unknown tool '{name}'"
    if meta.executor != ExecutorType.BACKEND:
        return f"Error: '{name}' is not a backend tool"
    return f"Error: no backend executor registered for '{name}'"
