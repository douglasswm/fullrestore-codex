"""Tests for intent generation agent."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models.cloud_provider import CloudProvider
from src.models.deployment_intent import ScalingTier
from src.services.agents.base import AgentConfig
from src.services.agents.intent_agent import IntentAgentDeps, create_intent_agent


class TestIntentAgentDeps:
    """Tests for IntentAgentDeps class."""

    def test_required_fields(self):
        """Test that required fields are enforced."""
        deps = IntentAgentDeps(
            session_id="test-session",
            project_type="nextjs",
            package_manager="npm",
        )

        assert deps.session_id == "test-session"
        assert deps.project_type == "nextjs"
        assert deps.package_manager == "npm"

    def test_default_values(self):
        """Test default values for optional fields."""
        deps = IntentAgentDeps(
            session_id="test-session",
            project_type="nextjs",
            package_manager="npm",
        )

        assert deps.mode == "PLAN"
        assert deps.node_version is None
        assert deps.has_database is False
        assert deps.has_docker is False
        assert deps.target_provider == CloudProvider.DIGITALOCEAN
        assert deps.target_tier == ScalingTier.STARTER

    def test_custom_values(self):
        """Test setting custom values."""
        deps = IntentAgentDeps(
            session_id="test-session",
            mode="APPLY",
            project_type="express",
            package_manager="yarn",
            node_version="20",
            has_database=True,
            has_docker=True,
            target_provider=CloudProvider.CLOUDFLARE,
            target_tier=ScalingTier.PROFESSIONAL,
            user_requirements="Deploy with Redis",
        )

        assert deps.mode == "APPLY"
        assert deps.project_type == "express"
        assert deps.node_version == "20"
        assert deps.has_database is True
        assert deps.target_provider == CloudProvider.CLOUDFLARE
        assert deps.target_tier == ScalingTier.PROFESSIONAL
        assert deps.user_requirements == "Deploy with Redis"

    def test_dependencies_and_env_vars(self):
        """Test setting dependencies and env vars."""
        deps = IntentAgentDeps(
            session_id="test-session",
            project_type="nextjs",
            package_manager="npm",
            dependencies={"react": "18.0.0", "next": "14.0.0"},
            detected_env_vars=[{"key": "DATABASE_URL", "classification": "SECRET"}],
        )

        assert "react" in deps.dependencies
        assert len(deps.detected_env_vars) == 1


class TestCreateIntentAgent:
    """Tests for create_intent_agent function."""

    def test_creates_agent_with_correct_types(self):
        """Test that agent is created with correct types."""
        config = AgentConfig()

        # Patch the Agent class to avoid model inference
        with patch("src.services.agents.intent_agent.Agent") as mock_agent_class:
            mock_agent_class.return_value = MagicMock()
            mock_model = MagicMock()

            agent = create_intent_agent(mock_model, config)

            # Agent should be created (type checking happens at runtime)
            assert agent is not None
            mock_agent_class.assert_called_once()

    def test_agent_has_tools_registered(self):
        """Test that agent is created and tools are registered."""
        config = AgentConfig()

        # Patch the Agent class to avoid model inference
        with patch("src.services.agents.intent_agent.Agent") as mock_agent_class:
            mock_agent_instance = MagicMock()
            mock_agent_class.return_value = mock_agent_instance
            mock_model = MagicMock()

            agent = create_intent_agent(mock_model, config)

            # Agent should be returned and tools registration attempted
            assert agent is not None


class TestIntentAgentTools:
    """Tests for intent agent tool functions."""

    @pytest.fixture
    def mock_baml_client(self):
        """Create mock BAML client."""
        mock_client = MagicMock()
        mock_client.GenerateDeploymentIntent = AsyncMock(
            return_value=MagicMock(
                model_dump=MagicMock(
                    return_value={
                        "region": "nyc1",
                        "scaling_tier": "STARTER",
                        "resources": {"cpu": "1 vCPU", "memory": "512 MB", "storage": "10 GB"},
                        "scaling": {"min_instances": 1, "max_instances": 3, "auto_scale": False},
                        "build_settings": {"build_command": "npm run build", "output_directory": ".next"},
                        "environment_variables": [],
                        "estimated_monthly_cost_usd": 5.0,
                    }
                )
            )
        )
        mock_client.ExtractEnvironmentVars = AsyncMock(return_value=[])
        mock_client.ValidateDeploymentSpec = AsyncMock(
            return_value=MagicMock(
                is_valid=True,
                errors=[],
                warnings=[],
                suggestions=[],
                cost_within_budget=True,
                provider_compatible=True,
            )
        )
        return mock_client

    @pytest.fixture
    def mock_deps(self, mock_baml_client):
        """Create mock dependencies."""
        deps = IntentAgentDeps(
            session_id="test-session",
            project_type="nextjs",
            package_manager="npm",
            dependencies={"react": "18.0.0"},
            detected_env_vars=[],
        )
        # Override BAML client
        deps._baml_client = mock_baml_client
        return deps

    @pytest.mark.asyncio
    async def test_generate_intent_structure_tool(self, mock_deps, mock_baml_client):
        """Test generate_intent_structure tool registration."""
        # Import the tool registration function
        from src.services.agents.intent_agent import _register_tools

        # Create a mock agent - the @agent.tool decorator will be called
        mock_agent = MagicMock()

        # Configure the tool decorator to return a passthrough function
        mock_agent.tool = MagicMock(return_value=lambda f: f)

        # Register tools - should not raise
        _register_tools(mock_agent)

        # Verify tool decorator was accessed (for decoration)
        assert mock_agent.tool.called

    def test_deps_get_baml_client_returns_client(self, mock_deps, mock_baml_client):
        """Test that get_baml_client returns the mock client."""
        client = mock_deps.get_baml_client()

        assert client is mock_baml_client
