"""Tests for tool registry and definitions."""

from src.models.agent_session import AgentMode
from src.services.tools import ToolCall, ToolCategory, ToolDefinition, ToolResult, tool_registry


class TestToolDefinition:
    """Tests for ToolDefinition model."""

    def test_create_tool_definition(self):
        """Test creating a tool definition."""
        tool = ToolDefinition(
            name="test_tool",
            description="A test tool",
            category=ToolCategory.COGNITIVE,
            input_schema={
                "type": "object",
                "properties": {
                    "arg1": {"type": "string"},
                },
                "required": ["arg1"],
            },
        )

        assert tool.name == "test_tool"
        assert tool.category == ToolCategory.COGNITIVE
        assert tool.requires_approval is False

    def test_to_claude_tool_format(self):
        """Test conversion to Claude API format."""
        tool = ToolDefinition(
            name="get_pricing",
            description="Get resource pricing",
            category=ToolCategory.COGNITIVE,
            input_schema={
                "type": "object",
                "properties": {
                    "resource_type": {"type": "string"},
                },
            },
        )

        claude_format = tool.to_claude_tool()

        assert claude_format["name"] == "get_pricing"
        assert claude_format["description"] == "Get resource pricing"
        assert "input_schema" in claude_format


class TestToolResult:
    """Tests for ToolResult model."""

    def test_success_result(self):
        """Test successful tool result."""
        result = ToolResult(
            tool_name="test_tool",
            success=True,
            result={"data": "value"},
        )

        assert result.success is True
        assert result.error is None
        assert result.result == {"data": "value"}

    def test_error_result(self):
        """Test error tool result."""
        result = ToolResult(
            tool_name="test_tool",
            success=False,
            error="Something went wrong",
        )

        assert result.success is False
        assert result.error == "Something went wrong"

    def test_to_claude_result_success(self):
        """Test conversion to Claude result format for success."""
        result = ToolResult(
            tool_name="test_tool",
            success=True,
            result="Operation completed",
        )

        claude_result = result.to_claude_result()

        assert claude_result["type"] == "tool_result"
        assert claude_result["is_error"] is False
        assert "Operation completed" in claude_result["content"]

    def test_to_claude_result_error(self):
        """Test conversion to Claude result format for error."""
        result = ToolResult(
            tool_name="test_tool",
            success=False,
            error="Failed to execute",
        )

        claude_result = result.to_claude_result()

        assert claude_result["type"] == "tool_result"
        assert claude_result["is_error"] is True
        assert "Failed to execute" in claude_result["content"]


class TestToolRegistry:
    """Tests for ToolRegistry."""

    def test_registered_cognitive_tools(self):
        """Test that cognitive tools are registered."""
        tools = tool_registry.list_tools()

        assert "get_resource_pricing" in tools
        assert "validate_resource_spec" in tools
        assert "recommend_resource_size" in tools
        assert "detect_build_config" in tools

    def test_registered_execution_tools(self):
        """Test that execution tools are registered."""
        tools = tool_registry.list_tools()

        assert "terraform_plan" in tools
        assert "terraform_apply" in tools
        assert "rollback" in tools
        assert "get_error_diagnosis" in tools

    def test_get_tool(self):
        """Test getting a tool by name."""
        tool = tool_registry.get_tool("get_resource_pricing")

        assert tool is not None
        assert tool.name == "get_resource_pricing"
        assert tool.category == ToolCategory.COGNITIVE

    def test_get_nonexistent_tool(self):
        """Test getting a nonexistent tool."""
        tool = tool_registry.get_tool("nonexistent_tool")

        assert tool is None

    def test_plan_mode_tools(self):
        """Test tools available in PLAN mode."""
        tools = tool_registry.get_tools_for_mode(AgentMode.PLAN)
        tool_names = [t.name for t in tools]

        # Cognitive tools should be available
        assert "get_resource_pricing" in tool_names
        assert "validate_resource_spec" in tool_names
        assert "terraform_plan" in tool_names  # Read-only, available in PLAN

        # Execution tools should NOT be available in PLAN mode
        assert "terraform_apply" not in tool_names
        assert "rollback" not in tool_names

    def test_apply_mode_tools(self):
        """Test tools available in APPLY mode."""
        tools = tool_registry.get_tools_for_mode(AgentMode.APPLY)
        tool_names = [t.name for t in tools]

        # All tools should be available in APPLY mode
        assert "get_resource_pricing" in tool_names
        assert "terraform_plan" in tool_names
        assert "terraform_apply" in tool_names
        assert "rollback" in tool_names

    def test_is_tool_allowed_plan(self):
        """Test tool permission checking in PLAN mode."""
        # Cognitive tools should be allowed
        assert tool_registry.is_tool_allowed("get_resource_pricing", AgentMode.PLAN) is True
        assert tool_registry.is_tool_allowed("validate_resource_spec", AgentMode.PLAN) is True

        # Execution tools should NOT be allowed
        assert tool_registry.is_tool_allowed("terraform_apply", AgentMode.PLAN) is False
        assert tool_registry.is_tool_allowed("rollback", AgentMode.PLAN) is False

    def test_is_tool_allowed_apply(self):
        """Test tool permission checking in APPLY mode."""
        # All tools should be allowed in APPLY mode
        assert tool_registry.is_tool_allowed("get_resource_pricing", AgentMode.APPLY) is True
        assert tool_registry.is_tool_allowed("terraform_apply", AgentMode.APPLY) is True
        assert tool_registry.is_tool_allowed("rollback", AgentMode.APPLY) is True

    def test_get_claude_tools_format(self):
        """Test getting tools in Claude API format."""
        tools = tool_registry.get_claude_tools(AgentMode.PLAN)

        assert isinstance(tools, list)
        assert len(tools) > 0

        # Check format of first tool
        tool = tools[0]
        assert "name" in tool
        assert "description" in tool
        assert "input_schema" in tool


class TestToolCall:
    """Tests for ToolCall model."""

    def test_create_tool_call(self):
        """Test creating a tool call."""
        call = ToolCall(
            id="tool_123",
            name="get_resource_pricing",
            inputs={"resource_type": "droplet"},
        )

        assert call.id == "tool_123"
        assert call.name == "get_resource_pricing"
        assert call.inputs["resource_type"] == "droplet"

    def test_tool_call_empty_inputs(self):
        """Test tool call with empty inputs."""
        call = ToolCall(
            id="tool_456",
            name="list_resources",
        )

        assert call.inputs == {}
