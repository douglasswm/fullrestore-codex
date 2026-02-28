"""Tests for tool executor."""

import pytest

from src.models.agent_session import AgentMode
from src.services.tool_executor import ToolExecutor, execute_tool
from src.services.tools import ToolCall


@pytest.mark.asyncio
class TestToolExecutor:
    """Tests for ToolExecutor."""

    async def test_execute_cognitive_tool(self):
        """Test executing a cognitive tool."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        result = await executor.execute(
            tool_name="get_resource_pricing",
            inputs={"resource_type": "droplet", "size": "s-1vcpu-1gb"},
        )

        assert result.success is True
        assert result.tool_name == "get_resource_pricing"
        assert result.result is not None
        assert result.result["monthly_cost_usd"] == 6.0

    async def test_execute_tool_permission_denied(self):
        """Test that execution tools are blocked in PLAN mode."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        result = await executor.execute(
            tool_name="terraform_apply",
            inputs={"deployment_id": "123e4567-e89b-12d3-a456-426614174000"},
        )

        assert result.success is False
        assert "APPLY mode" in result.error

    async def test_execute_tool_in_apply_mode(self):
        """Test that execution tools work in APPLY mode."""
        executor = ToolExecutor(mode=AgentMode.APPLY)

        result = await executor.execute(
            tool_name="terraform_plan",
            inputs={"deployment_id": "123e4567-e89b-12d3-a456-426614174000"},
        )

        assert result.success is True
        assert result.tool_name == "terraform_plan"

    async def test_execute_unknown_tool(self):
        """Test executing an unknown tool."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        result = await executor.execute(
            tool_name="nonexistent_tool",
            inputs={},
        )

        assert result.success is False
        assert "Unknown tool" in result.error

    async def test_execute_with_missing_required_field(self):
        """Test executing with missing required input."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        result = await executor.execute(
            tool_name="get_resource_pricing",
            inputs={},  # Missing required 'resource_type'
        )

        assert result.success is False
        assert "Missing required field" in result.error

    async def test_execute_tool_call(self):
        """Test executing a ToolCall object."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        tool_call = ToolCall(
            id="call_123",
            name="validate_resource_spec",
            inputs={
                "resource_type": "droplet",
                "spec": {"size": "s-1vcpu-1gb", "region": "nyc1"},
            },
        )

        result = await executor.execute_tool_call(tool_call)

        assert result.success is True
        assert result.result["valid"] is True

    async def test_execute_batch_sequential(self):
        """Test batch execution in sequential mode."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        tool_calls = [
            ToolCall(
                id="call_1",
                name="get_resource_pricing",
                inputs={"resource_type": "droplet", "size": "s-1vcpu-1gb"},
            ),
            ToolCall(
                id="call_2",
                name="get_resource_pricing",
                inputs={"resource_type": "database"},
            ),
        ]

        results = await executor.execute_batch(tool_calls, parallel=False)

        assert len(results) == 2
        assert all(r.success for r in results)

    async def test_execute_batch_parallel(self):
        """Test batch execution in parallel mode."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        tool_calls = [
            ToolCall(
                id="call_1",
                name="get_resource_pricing",
                inputs={"resource_type": "droplet"},
            ),
            ToolCall(
                id="call_2",
                name="get_resource_pricing",
                inputs={"resource_type": "load_balancer"},
            ),
        ]

        results = await executor.execute_batch(tool_calls, parallel=True)

        assert len(results) == 2
        assert all(r.success for r in results)

    async def test_execution_history(self):
        """Test that execution history is recorded."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        await executor.execute(
            tool_name="get_resource_pricing",
            inputs={"resource_type": "droplet"},
        )

        history = executor.get_history()

        assert len(history) == 1
        assert history[0].tool_name == "get_resource_pricing"
        assert history[0].result.success is True
        assert history[0].duration_ms >= 0

    async def test_clear_history(self):
        """Test clearing execution history."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        await executor.execute(
            tool_name="get_resource_pricing",
            inputs={"resource_type": "droplet"},
        )

        executor.clear_history()

        assert len(executor.get_history()) == 0

    async def test_format_results_for_claude(self):
        """Test formatting results for Claude API."""
        executor = ToolExecutor(mode=AgentMode.PLAN)

        result = await executor.execute(
            tool_name="get_resource_pricing",
            inputs={"resource_type": "droplet"},
        )

        formatted = executor.format_results_for_claude(
            [
                ("tool_use_123", result),
            ]
        )

        assert len(formatted) == 1
        assert formatted[0]["tool_use_id"] == "tool_use_123"
        assert formatted[0]["type"] == "tool_result"
        assert formatted[0]["is_error"] is False


@pytest.mark.asyncio
class TestExecuteToolFunction:
    """Tests for the execute_tool convenience function."""

    async def test_execute_tool_convenience(self):
        """Test the convenience function."""
        result = await execute_tool(
            tool_name="get_resource_pricing",
            inputs={"resource_type": "droplet", "size": "s-2vcpu-4gb"},
            mode=AgentMode.PLAN,
        )

        assert result.success is True
        assert result.result["monthly_cost_usd"] == 24.0


@pytest.mark.asyncio
class TestCognitiveTools:
    """Integration tests for cognitive tools."""

    async def test_get_resource_pricing_droplet(self):
        """Test getting droplet pricing."""
        result = await execute_tool(
            "get_resource_pricing",
            {"resource_type": "droplet", "size": "s-1vcpu-1gb"},
        )

        assert result.success
        assert result.result["monthly_cost_usd"] == 6.0
        assert result.result["hourly_cost_usd"] > 0

    async def test_get_resource_pricing_list_sizes(self):
        """Test listing available sizes."""
        result = await execute_tool(
            "get_resource_pricing",
            {"resource_type": "droplet"},
        )

        assert result.success
        assert "available_sizes" in result.result
        assert len(result.result["available_sizes"]) > 0

    async def test_validate_resource_spec_valid(self):
        """Test validating a valid resource spec."""
        result = await execute_tool(
            "validate_resource_spec",
            {
                "resource_type": "droplet",
                "spec": {"size": "s-1vcpu-1gb", "region": "nyc1"},
            },
        )

        assert result.success
        assert result.result["valid"] is True
        assert len(result.result["errors"]) == 0

    async def test_validate_resource_spec_invalid(self):
        """Test validating an invalid resource spec."""
        result = await execute_tool(
            "validate_resource_spec",
            {
                "resource_type": "droplet",
                "spec": {"size": "invalid-size"},
            },
        )

        assert result.success
        assert result.result["valid"] is False
        assert len(result.result["errors"]) > 0

    async def test_recommend_resource_size(self):
        """Test resource size recommendations."""
        result = await execute_tool(
            "recommend_resource_size",
            {
                "workload_type": "web",
                "expected_traffic": "medium",
                "has_database": True,
            },
        )

        assert result.success
        assert "compute" in result.result
        assert "database" in result.result
        assert result.result["estimated_monthly_cost_usd"] > 0

    async def test_detect_build_config_nextjs(self):
        """Test build config detection for Next.js."""
        result = await execute_tool(
            "detect_build_config",
            {
                "repo_analysis": {
                    "project_type": "nextjs",
                    "has_docker": False,
                    "has_typescript": True,
                },
            },
        )

        assert result.success
        assert result.result["build_command"] == "npm run build"
        assert result.result["output_directory"] == ".next"


@pytest.mark.asyncio
class TestExecutionTools:
    """Integration tests for execution tools (APPLY mode)."""

    async def test_terraform_plan(self):
        """Test terraform plan tool."""
        result = await execute_tool(
            "terraform_plan",
            {"deployment_id": "123e4567-e89b-12d3-a456-426614174000"},
            mode=AgentMode.APPLY,
        )

        assert result.success
        assert "changes" in result.result

    async def test_get_error_diagnosis(self):
        """Test error diagnosis tool."""
        result = await execute_tool(
            "get_error_diagnosis",
            {"error_message": "Rate limit exceeded: 429 Too Many Requests"},
            mode=AgentMode.APPLY,
        )

        assert result.success
        assert result.result["diagnosis"] == "API rate limit exceeded"
        assert len(result.result["suggested_fixes"]) > 0

    async def test_terraform_apply_requires_approval(self):
        """Test that terraform apply without approval fails."""
        result = await execute_tool(
            "terraform_apply",
            {
                "deployment_id": "123e4567-e89b-12d3-a456-426614174000",
                "plan_approved": False,
            },
            mode=AgentMode.APPLY,
        )

        assert result.success
        assert result.result["success"] is False
        assert result.result["requires_approval"] is True
