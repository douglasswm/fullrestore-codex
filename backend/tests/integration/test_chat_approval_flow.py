"""
Integration tests for the two-phase chat approval flow.

Tests the full flow: plan → approve → terraform → approve → deploy
via the orchestrator agent.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest


class TestTwoPhaseApprovalFlow:
    """Integration tests for the plan → terraform → deploy flow."""

    @pytest.fixture
    def mock_deps(self):
        """Create mock OrchestratorDeps."""
        from src.services.agents.orchestrator_agent import OrchestratorDeps

        session = MagicMock()
        session.chat_flow_phase = None
        session.current_intent = None
        session.terraform_result = None
        session.terraform_files = None
        session.repository_id = uuid4()

        return OrchestratorDeps(
            session_id=uuid4(),
            user_uuid=uuid4(),
            repository_id=uuid4(),
            access_token="test-token",
            repo_full_name="user/my-app",
            default_branch="main",
            message_history=[],
            session=session,
        )

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_full_two_phase_flow(self, mock_deps):
        """Plan → approve → terraform → approve should complete successfully."""
        from src.models.deployment_plan import DeploymentPlan
        from src.services.agents.orchestrator_agent import (
            build_context_lake,
            generate_deployment_plan,
            generate_terraform,
        )

        # Phase 1: Build context
        mock_context = MagicMock()
        mock_context.detected_services = [{"name": "web", "project_type": "nextjs"}]
        mock_context.provider_version = "2.34.0"

        mock_ctx = MagicMock()
        mock_ctx.deps = mock_deps

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.api.chat._build_context_lake", new_callable=AsyncMock, return_value=mock_context),
        ):
            mock_ws.publish_task_step_update = AsyncMock()
            mock_ws.publish_tool_execution = AsyncMock()
            await build_context_lake(mock_ctx, provider="digitalocean")
            assert mock_deps._context is mock_context

        # Phase 2: Generate plan
        mock_plan = MagicMock(spec=DeploymentPlan)
        mock_plan.provider = "digitalocean"
        mock_plan.region = "nyc1"
        mock_plan.project_type = "nextjs"
        mock_plan.resources_planned = ["digitalocean_app"]
        mock_plan.estimated_monthly_cost = 12.0
        mock_plan.assumptions = ["Node.js 20"]
        mock_plan.risks = []
        mock_plan.model_dump.return_value = {"provider": "digitalocean"}

        # Allow session.model_copy to work
        updated_session = MagicMock()
        updated_session.chat_flow_phase = "plan_generated"
        mock_deps.session.model_copy.return_value = updated_session

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.services.agents.orchestrator_agent.chat_service") as mock_svc,
            patch("src.services.agents.plan_agent.run_plan_agent", new_callable=AsyncMock, return_value=mock_plan),
            patch("src.api.chat._build_plan_components", return_value=[{"type": "plan_summary"}]),
        ):
            mock_ws.publish_task_step_update = AsyncMock()
            mock_ws.publish_tool_execution = AsyncMock()
            mock_ws.publish_deployment_phase = AsyncMock()

            mock_svc.set_deployment_plan = AsyncMock()

            result = await generate_deployment_plan(mock_ctx, "deploy my app")
            assert "digitalocean" in result

        # Phase 3: User approves → generate terraform
        mock_deps.session = updated_session
        updated_session.chat_flow_phase = "plan_generated"

        mock_terraform = MagicMock()
        mock_terraform.total_monthly_cost = 24.0
        mock_terraform.resource_count = 3
        mock_terraform.resources_created = ["digitalocean_app.web"]
        mock_terraform.warnings = []

        mock_files = {"main.tf": "resource ..."}
        mock_metadata = {"success": True}

        tf_session = MagicMock()
        tf_session.chat_flow_phase = "terraform_generated"
        updated_session.model_copy.return_value = tf_session

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.services.agents.orchestrator_agent.chat_service") as mock_svc,
            patch(
                "src.api.chat._generate_terraform",
                new_callable=AsyncMock,
                return_value=(mock_terraform, mock_files, mock_metadata),
            ),
            patch("src.api.chat._build_terraform_components", return_value=[{"type": "file_changes"}]),
        ):
            mock_ws.publish_task_step_update = AsyncMock()
            mock_ws.publish_tool_execution = AsyncMock()
            mock_ws.publish_deployment_phase = AsyncMock()
            mock_ws.publish_terraform_generated = AsyncMock()
            mock_svc.set_terraform_result = AsyncMock()
            mock_svc.set_chat_flow_phase = AsyncMock()

            result = await generate_terraform(mock_ctx, "deploy my app")
            assert "3 resources" in result

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_plan_rejection_allows_regeneration(self, mock_deps):
        """After plan rejection, a new plan can be generated."""
        from src.services.agents.orchestrator_agent import generate_deployment_plan

        mock_deps._context = MagicMock()

        mock_plan = MagicMock()
        mock_plan.provider = "digitalocean"
        mock_plan.region = "nyc1"
        mock_plan.project_type = "nextjs"
        mock_plan.resources_planned = ["digitalocean_app"]
        mock_plan.estimated_monthly_cost = 12.0
        mock_plan.assumptions = ["Node.js 20"]
        mock_plan.risks = []
        mock_plan.model_dump.return_value = {"provider": "digitalocean"}

        mock_deps.session.model_copy.return_value = MagicMock()

        mock_ctx = MagicMock()
        mock_ctx.deps = mock_deps

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.services.agents.orchestrator_agent.chat_service") as mock_svc,
            patch("src.services.agents.plan_agent.run_plan_agent", new_callable=AsyncMock, return_value=mock_plan),
            patch("src.api.chat._build_plan_components", return_value=[]),
        ):
            mock_ws.publish_task_step_update = AsyncMock()
            mock_ws.publish_tool_execution = AsyncMock()
            mock_ws.publish_deployment_phase = AsyncMock()

            mock_svc.set_deployment_plan = AsyncMock()

            # First plan
            result1 = await generate_deployment_plan(mock_ctx, "deploy my app")
            assert "digitalocean" in result1

            # Regenerate after rejection (user says "use AWS instead")
            mock_plan.provider = "aws"
            mock_plan.model_dump.return_value = {"provider": "aws"}

            result2 = await generate_deployment_plan(mock_ctx, "use AWS instead")
            assert "aws" in result2

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_terraform_requires_plan_approval_first(self, mock_deps):
        """Terraform generation should fail without an approved plan."""
        from src.services.agents.orchestrator_agent import generate_terraform

        mock_deps.session.chat_flow_phase = None  # No plan generated
        mock_deps._context = MagicMock()

        mock_ctx = MagicMock()
        mock_ctx.deps = mock_deps

        result = await generate_terraform(mock_ctx, "deploy")
        assert "Error" in result
        assert "approved plan" in result
