"""Tool definitions for the AI DevOps assistant.

This package provides the tool infrastructure for enabling Claude to interact
with infrastructure resources through a structured tool interface.

Tools are divided into two categories:
- Cognitive tools: Read-only, safe operations (available in PLAN mode)
- Execution tools: Write operations (only available in APPLY mode)
"""

# Import modules to trigger tool registration
from src.services.tools import (
    cognitive,  # noqa: F401
    execution,  # noqa: F401
    interactive,  # noqa: F401
)
from src.services.tools.registry import (
    ToolCall,
    ToolCategory,
    ToolDefinition,
    ToolRegistry,
    ToolResult,
    tool_registry,
)

__all__ = [
    "ToolCall",
    "ToolCategory",
    "ToolDefinition",
    "ToolRegistry",
    "ToolResult",
    "tool_registry",
]
