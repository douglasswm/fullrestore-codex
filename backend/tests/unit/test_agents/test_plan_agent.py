"""Tests for the plan agent (Phase 1 of two-phase deployment flow)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models.deployment_plan import DeploymentPlan
from src.services.agents.plan_agent import (
    _build_plan_prompt,
    create_plan_agent,
    run_plan_agent,
)
from src.services.agents.terraform_agent import TerraformAgentDeps


@pytest.fixture
def mock_context():
    """Create a mock ContextLakeResult."""
    context = MagicMock()
    context.provider = "digitalocean"
    context.provider_version = "2.34.0"
    context.repository_url = "user/my-app"
    context.branch = "main"
    context.detected_services = [{"name": "web", "project_type": "nextjs"}]
    context.environment_variables = []
    context.required_tags = {}
    context.blocked_resources = []
    return context


@pytest.fixture
def deps(mock_context):
    """Create TerraformAgentDeps with mocked context."""
    return TerraformAgentDeps(
        context=mock_context,
        model_choice="sonnet",
        scaling_tier="starter",
        user_requirements="Deploy my Next.js app",
        mode="PLAN",
    )


class TestPlanAgentCreation:
    """Tests for plan agent creation and configuration."""

    def test_creates_agent_with_tools(self):
        """Plan agent should be created with schema query tools."""
        with patch("pydantic_ai.models.infer_model") as mock_infer:
            mock_infer.return_value = MagicMock()
            agent = create_plan_agent("test")
            assert agent is not None

    def test_build_plan_prompt_includes_context(self, deps):
        """Prompt should include provider and project info."""
        prompt = _build_plan_prompt(deps)

        assert "digitalocean" in prompt
        assert "2.34.0" in prompt
        assert "user/my-app" in prompt
        assert "starter" in prompt

    def test_build_plan_prompt_includes_user_requirements(self, deps):
        """Prompt should include user requirements when provided."""
        prompt = _build_plan_prompt(deps)

        assert "Deploy my Next.js app" in prompt

    def test_build_plan_prompt_without_user_requirements(self, deps):
        """Prompt should work without user requirements."""
        deps.user_requirements = None
        prompt = _build_plan_prompt(deps)

        assert "User Requirements" not in prompt


class TestRunPlanAgent:
    """Tests for running the plan agent."""

    @pytest.mark.asyncio
    async def test_run_plan_agent_returns_deployment_plan(self, deps):
        """run_plan_agent should return a DeploymentPlan."""
        mock_plan = DeploymentPlan(
            provider="digitalocean",
            region="nyc1",
            project_type="nextjs",
            resources_planned=["digitalocean_app"],
            estimated_monthly_cost=12.0,
        )

        mock_result = MagicMock()
        mock_result.output = mock_plan

        mock_agent = MagicMock()
        mock_agent.run = AsyncMock(return_value=mock_result)

        with patch("src.services.agents.plan_agent.create_plan_agent", return_value=mock_agent):
            plan = await run_plan_agent(deps, model="test-model")

            assert isinstance(plan, DeploymentPlan)
            assert plan.provider == "digitalocean"
            assert plan.estimated_monthly_cost == 12.0

    @pytest.mark.asyncio
    async def test_plan_agent_preserves_user_requirements(self, deps):
        """Plan agent should preserve user_requirements from deps."""
        mock_plan = DeploymentPlan(
            provider="digitalocean",
            region="nyc1",
            project_type="nextjs",
            user_requirements="",  # Agent might not set it
        )

        mock_result = MagicMock()
        mock_result.output = mock_plan

        mock_agent = MagicMock()
        mock_agent.run = AsyncMock(return_value=mock_result)

        with patch("src.services.agents.plan_agent.create_plan_agent", return_value=mock_agent):
            plan = await run_plan_agent(deps, model="test-model")

            # Should be backfilled from deps
            assert plan.user_requirements == "Deploy my Next.js app"

    @pytest.mark.asyncio
    async def test_plan_agent_uses_context_lake(self, deps):
        """Plan agent should pass context to the agent run."""
        mock_plan = DeploymentPlan(
            provider="digitalocean",
            region="nyc1",
            project_type="nextjs",
        )

        mock_result = MagicMock()
        mock_result.output = mock_plan

        mock_agent = MagicMock()
        mock_agent.run = AsyncMock(return_value=mock_result)

        with patch("src.services.agents.plan_agent.create_plan_agent", return_value=mock_agent):
            await run_plan_agent(deps, model="test-model")

            # Agent should be called with deps containing context
            call_kwargs = mock_agent.run.call_args
            assert call_kwargs.kwargs["deps"] is deps
            assert call_kwargs.kwargs["deps"].context is not None
