"""Tests for step_orchestrator module."""

from unittest.mock import AsyncMock, patch

import pytest

from src.services.step_orchestrator import (
    PhasePlan,
    StepDefinition,
    StepOrchestrator,
    build_plan_refinement_phase,
    build_planning_phase,
    build_terraform_phase,
    build_terraform_refinement_phase,
)


@pytest.fixture
def mock_ws_manager():
    """Mock chat_websocket_manager."""
    with patch("src.services.step_orchestrator.chat_websocket_manager") as mock:
        mock.publish_task_plan = AsyncMock()
        mock.publish_task_step_update = AsyncMock()
        yield mock


@pytest.fixture
def sample_plan():
    """Create a sample phase plan."""
    return PhasePlan(
        request_summary="Deploy Next.js app to DigitalOcean",
        steps=[
            StepDefinition(id="s-1", action="Step 1", description="First step"),
            StepDefinition(id="s-2", action="Step 2", description="Second step", tool_name="some_tool"),
        ],
        estimated_duration_minutes=2,
        risks=["Network latency"],
        requires_user_approval=False,
    )


class TestBuilderFunctions:
    """Test phase plan builder functions."""

    def test_build_planning_phase(self):
        plan = build_planning_phase("Deploy app")
        assert plan.request_summary == "Deploy app"
        assert len(plan.steps) == 4
        assert plan.steps[0].id == "plan-1"
        assert plan.steps[1].id == "plan-2"
        assert plan.steps[2].id == "plan-3"
        assert plan.steps[3].id == "plan-4"
        assert plan.requires_user_approval is False

    def test_build_plan_refinement_phase(self):
        plan = build_plan_refinement_phase("Refine plan")
        assert plan.request_summary == "Refine plan"
        assert len(plan.steps) == 4
        assert plan.steps[0].id == "plan-1"
        assert "feedback" in plan.steps[0].action.lower() or "feedback" in plan.steps[0].description.lower()

    def test_build_terraform_phase(self):
        plan = build_terraform_phase("Generate Terraform")
        assert plan.request_summary == "Generate Terraform"
        assert len(plan.steps) == 4
        assert plan.steps[0].id == "tf-1"
        assert plan.steps[1].id == "tf-2"
        assert plan.steps[2].id == "tf-3"
        assert plan.steps[3].id == "tf-4"

    def test_build_terraform_refinement_phase(self):
        plan = build_terraform_refinement_phase("Refine Terraform")
        assert plan.request_summary == "Refine Terraform"
        assert len(plan.steps) == 4
        assert plan.steps[0].id == "tfr-1"
        assert plan.steps[1].id == "tfr-2"
        assert plan.steps[2].id == "tfr-3"
        assert plan.steps[3].id == "tfr-4"

    def test_builder_returns_new_list_each_time(self):
        """Ensure builders don't share mutable step lists."""
        plan1 = build_planning_phase("A")
        plan2 = build_planning_phase("B")
        assert plan1.steps is not plan2.steps


class TestStepOrchestrator:
    """Test StepOrchestrator class."""

    @pytest.mark.asyncio
    async def test_publish_plan(self, mock_ws_manager, sample_plan):
        orchestrator = StepOrchestrator("session-123", sample_plan)
        await orchestrator.publish_plan()

        mock_ws_manager.publish_task_plan.assert_awaited_once()
        call_args = mock_ws_manager.publish_task_plan.call_args
        assert call_args[0][0] == "session-123"

        plan_dict = call_args[0][1]
        assert plan_dict["request_summary"] == "Deploy Next.js app to DigitalOcean"
        assert len(plan_dict["steps"]) == 2
        assert plan_dict["steps"][0]["id"] == "s-1"
        assert plan_dict["steps"][0]["status"] == "pending"
        assert plan_dict["steps"][1]["tool_name"] == "some_tool"
        assert plan_dict["risks"] == ["Network latency"]
        assert plan_dict["requires_user_approval"] is False

    @pytest.mark.asyncio
    async def test_step_success(self, mock_ws_manager, sample_plan):
        orchestrator = StepOrchestrator("session-123", sample_plan)

        async with orchestrator.step("s-1"):
            pass  # simulate work

        # Should have been called twice: running, then completed
        assert mock_ws_manager.publish_task_step_update.await_count == 2
        calls = mock_ws_manager.publish_task_step_update.call_args_list

        # First call: running
        assert calls[0][0] == ("session-123", "s-1", "running")
        # Second call: completed
        assert calls[1][0] == ("session-123", "s-1", "completed")

    @pytest.mark.asyncio
    async def test_step_failure(self, mock_ws_manager, sample_plan):
        orchestrator = StepOrchestrator("session-123", sample_plan)

        with pytest.raises(ValueError, match="boom"):
            async with orchestrator.step("s-2"):
                raise ValueError("boom")

        assert mock_ws_manager.publish_task_step_update.await_count == 2
        calls = mock_ws_manager.publish_task_step_update.call_args_list

        # First call: running
        assert calls[0][0] == ("session-123", "s-2", "running")
        # Second call: failed
        assert calls[1][0] == ("session-123", "s-2", "failed")

    @pytest.mark.asyncio
    async def test_multiple_steps_sequential(self, mock_ws_manager, sample_plan):
        orchestrator = StepOrchestrator("session-123", sample_plan)

        async with orchestrator.step("s-1"):
            pass
        async with orchestrator.step("s-2"):
            pass

        assert mock_ws_manager.publish_task_step_update.await_count == 4
        calls = mock_ws_manager.publish_task_step_update.call_args_list

        assert calls[0][0] == ("session-123", "s-1", "running")
        assert calls[1][0] == ("session-123", "s-1", "completed")
        assert calls[2][0] == ("session-123", "s-2", "running")
        assert calls[3][0] == ("session-123", "s-2", "completed")
