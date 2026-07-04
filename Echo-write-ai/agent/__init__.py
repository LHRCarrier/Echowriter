# Agent module — AI writing agent with chat + tool capabilities
# Phase 1: chat with retry, context management, section-based prompts
# Phase 2: tools + editing

from agent.orchestrator import AgentOrchestrator, SkillNotFoundError
from agent.context import AgentContext, ContextConfig, ContextManager
from agent.events import TextEvent, ErrorEvent, DoneEvent, EventBus, EventType
from agent.providers import LLMProvider, OpenAIProvider, ProviderError
from agent.prompt_builder import build_system_prompt, SectionBuilder, PromptSection

__all__ = [
    "AgentOrchestrator",
    "SkillNotFoundError",
    "AgentContext",
    "ContextConfig",
    "ContextManager",
    "TextEvent",
    "ErrorEvent",
    "DoneEvent",
    "EventBus",
    "EventType",
    "LLMProvider",
    "OpenAIProvider",
    "ProviderError",
    "build_system_prompt",
    "SectionBuilder",
    "PromptSection",
]
