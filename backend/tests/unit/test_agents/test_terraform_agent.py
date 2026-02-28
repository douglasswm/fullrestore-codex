"""Tests for the terraform generation agent."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models.terraform_output import TerraformGenerationResult
from src.services.agents.terraform_agent import (
    TerraformAgentDeps,
    TerraformAgentResult,
    _build_generation_prompt,
    create_terraform_agent,
    run_terraform_agent,
)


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
    context.required_tags = {"managed-by": "fullrestore"}
    context.blocked_resources = ["digitalocean_droplet"]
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


class TestTerraformAgentCreation:
    """Tests for terraform agent creation."""

    def test_creates_agent_with_tools(self):
        """Terraform agent should be created with schema query tools."""
        with patch("pydantic_ai.models.infer_model") as mock_infer:
            mock_infer.return_value = MagicMock()
            agent = create_terraform_agent("test")
            assert agent is not None


class TestBuildGenerationPrompt:
    """Tests for prompt building."""

    def test_prompt_includes_context(self, deps):
        """Prompt should include provider and project info."""
        prompt = _build_generation_prompt(deps)

        assert "digitalocean" in prompt
        assert "2.34.0" in prompt
        assert "user/my-app" in prompt

    def test_prompt_includes_required_tags(self, deps):
        """Prompt should include required tags."""
        prompt = _build_generation_prompt(deps)

        assert "managed-by" in prompt
        assert "fullrestore" in prompt

    def test_prompt_includes_blocked_resources(self, deps):
        """Prompt should include blocked resources."""
        prompt = _build_generation_prompt(deps)

        assert "digitalocean_droplet" in prompt


class TestRunTerraformAgent:
    """Tests for running the terraform agent."""

    @pytest.mark.asyncio
    async def test_run_terraform_agent_returns_result(self, deps):
        """run_terraform_agent should return TerraformGenerationResult."""
        mock_agent_result = TerraformAgentResult(
            main_tf='resource "digitalocean_app" "web" {}',
            variables_tf='variable "do_token" {}',
            outputs_tf='output "app_url" {}',
            provider_tf='provider "digitalocean" {}',
            reasoning="Using App Platform",
            estimated_monthly_cost=12.0,
            resources=["digitalocean_app.web"],
            warnings=[],
        )

        mock_result = MagicMock()
        mock_result.output = mock_agent_result

        mock_agent = MagicMock()
        mock_agent.run = AsyncMock(return_value=mock_result)

        with patch("src.services.agents.terraform_agent.create_terraform_agent", return_value=mock_agent):
            result = await run_terraform_agent(deps, model="test-model")

            assert isinstance(result, TerraformGenerationResult)
            assert result.success is True
            assert result.terraform is not None
            assert result.terraform.resource_count == 1

    @pytest.mark.asyncio
    async def test_run_terraform_agent_handles_failure(self, deps):
        """run_terraform_agent should return failure result on exception."""
        mock_agent = MagicMock()
        mock_agent.run = AsyncMock(side_effect=Exception("LLM error"))

        with patch("src.services.agents.terraform_agent.create_terraform_agent", return_value=mock_agent):
            result = await run_terraform_agent(deps, model="test-model")

            assert isinstance(result, TerraformGenerationResult)
            assert result.success is False
            assert result.terraform is None
            assert len(result.errors) == 1
            assert "LLM error" in result.errors[0].message

    @pytest.mark.asyncio
    async def test_terraform_agent_uses_context_lake(self, deps):
        """Terraform agent should pass context to the agent run."""
        mock_agent_result = TerraformAgentResult(
            main_tf='resource "digitalocean_app" "web" {}',
        )

        mock_result = MagicMock()
        mock_result.output = mock_agent_result

        mock_agent = MagicMock()
        mock_agent.run = AsyncMock(return_value=mock_result)

        with patch("src.services.agents.terraform_agent.create_terraform_agent", return_value=mock_agent):
            await run_terraform_agent(deps, model="test-model")

            call_kwargs = mock_agent.run.call_args
            assert call_kwargs.kwargs["deps"] is deps
            assert call_kwargs.kwargs["deps"].context is not None
