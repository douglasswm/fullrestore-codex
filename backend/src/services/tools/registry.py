"""Tool registry for agent tool definitions and routing.

Provides a centralized registry for tools that can be used by the AI agent,
including JSON schema validation, permission checking, and tool execution routing.
"""

from collections.abc import Callable
from enum import Enum
from typing import Any, TypeVar

from pydantic import BaseModel, Field

from src.models.agent_session import AgentMode


class ToolCategory(str, Enum):
    """Tool categories for permission management."""

    COGNITIVE = "cognitive"  # Read-only, safe tools
    EXECUTION = "execution"  # Write operations, requires APPLY mode


class ToolDefinition(BaseModel):
    """Definition of a tool available to the agent."""

    name: str = Field(..., description="Unique tool identifier")
    description: str = Field(..., description="Human-readable description for the LLM")
    category: ToolCategory = Field(..., description="Tool category for permissions")
    input_schema: dict[str, Any] = Field(..., description="JSON Schema for tool inputs")
    requires_approval: bool = Field(default=False, description="Requires human approval before execution")

    def to_claude_tool(self) -> dict[str, Any]:
        """Convert to Claude API tool format."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class ToolResult(BaseModel):
    """Result from tool execution."""

    tool_name: str = Field(..., description="Name of the tool that was executed")
    success: bool = Field(..., description="Whether execution succeeded")
    result: Any = Field(default=None, description="Tool output if successful")
    error: str | None = Field(default=None, description="Error message if failed")
    requires_approval: bool = Field(default=False, description="Whether result needs human approval")

    def to_claude_result(self) -> dict[str, Any]:
        """Convert to Claude API tool_result format."""
        if self.success:
            content = self.result if isinstance(self.result, str) else str(self.result)
        else:
            content = f"Error: {self.error}"

        return {
            "type": "tool_result",
            "tool_use_id": "",  # Will be set by caller
            "content": content,
            "is_error": not self.success,
        }


class ToolCall(BaseModel):
    """A tool call request from the LLM."""

    id: str = Field(..., description="Tool use ID from Claude")
    name: str = Field(..., description="Tool name")
    inputs: dict[str, Any] = Field(default_factory=dict, description="Tool inputs")


T = TypeVar("T")
ToolHandler = Callable[..., Any]


class ToolRegistry:
    """Registry for agent tools with validation and routing."""

    def __init__(self) -> None:
        """Initialize empty registry."""
        self._tools: dict[str, ToolDefinition] = {}
        self._handlers: dict[str, ToolHandler] = {}

    def register(
        self,
        name: str,
        description: str,
        category: ToolCategory,
        input_schema: dict[str, Any],
        handler: ToolHandler,
        requires_approval: bool = False,
    ) -> None:
        """Register a tool with the registry.

        Args:
            name: Unique tool identifier
            description: Description for the LLM
            category: Tool category for permissions
            input_schema: JSON Schema for inputs
            handler: Async function to execute the tool
            requires_approval: Whether tool requires human approval
        """
        self._tools[name] = ToolDefinition(
            name=name,
            description=description,
            category=category,
            input_schema=input_schema,
            requires_approval=requires_approval,
        )
        self._handlers[name] = handler

    def get_tool(self, name: str) -> ToolDefinition | None:
        """Get a tool definition by name."""
        return self._tools.get(name)

    def get_handler(self, name: str) -> ToolHandler | None:
        """Get a tool handler by name."""
        return self._handlers.get(name)

    def get_tools_for_mode(self, mode: AgentMode) -> list[ToolDefinition]:
        """Get tools available for a given agent mode.

        Args:
            mode: Agent mode (PLAN or APPLY)

        Returns:
            List of tool definitions available in this mode
        """
        if mode == AgentMode.APPLY:
            return list(self._tools.values())
        # PLAN mode only gets cognitive tools
        return [tool for tool in self._tools.values() if tool.category != ToolCategory.EXECUTION]

    def get_claude_tools(self, mode: AgentMode) -> list[dict[str, Any]]:
        """Get tools formatted for Claude API.

        Args:
            mode: Agent mode for permission filtering

        Returns:
            List of tool definitions in Claude API format
        """
        return [tool.to_claude_tool() for tool in self.get_tools_for_mode(mode)]

    def is_tool_allowed(self, name: str, mode: AgentMode) -> bool:
        """Check if a tool is allowed in the given mode.

        Args:
            name: Tool name
            mode: Agent mode

        Returns:
            True if tool is allowed
        """
        tool = self._tools.get(name)
        if not tool:
            return False

        # APPLY mode can use all tools
        if mode == AgentMode.APPLY:
            return True

        # PLAN mode can only use cognitive tools
        return tool.category == ToolCategory.COGNITIVE

    def list_tools(self) -> list[str]:
        """List all registered tool names."""
        return list(self._tools.keys())


# Global tool registry instance
tool_registry = ToolRegistry()
