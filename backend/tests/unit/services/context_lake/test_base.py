"""Tests for Context Lake base module."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.services.context_lake.base import (
    ContextLake,
    ContextLakeResult,
    DeploymentHistoryEntry,
    DetectedEnvVar,
    SecurityPolicy,
)


class TestDetectedEnvVar:
    """Tests for DetectedEnvVar model."""

    def test_basic_env_var(self):
        """Test creating a basic environment variable."""
        env = DetectedEnvVar(
            name="DATABASE_URL",
            source="analysis",
        )
        assert env.name == "DATABASE_URL"
        assert env.source == "analysis"
        assert env.is_secret is False
        assert env.default_value is None

    def test_secret_env_var(self):
        """Test creating a secret environment variable."""
        env = DetectedEnvVar(
            name="API_KEY",
            source=".env.example",
            is_secret=True,
        )
        assert env.name == "API_KEY"
        assert env.is_secret is True

    def test_env_var_with_default(self):
        """Test env var with default value."""
        env = DetectedEnvVar(
            name="NODE_ENV",
            source="dockerfile",
            default_value="production",
        )
        assert env.default_value == "production"


class TestDeploymentHistoryEntry:
    """Tests for DeploymentHistoryEntry model."""

    def test_successful_deployment(self):
        """Test creating a successful deployment entry."""
        entry = DeploymentHistoryEntry(
            deployment_id="deploy-123",
            provider="digitalocean",
            project_type="nextjs",
            terraform_config={"resource": {"digitalocean_app": {}}},
            success=True,
            created_at=datetime.now(UTC),
        )
        assert entry.success is True
        assert entry.provider == "digitalocean"

    def test_failed_deployment(self):
        """Test creating a failed deployment entry."""
        entry = DeploymentHistoryEntry(
            deployment_id="deploy-456",
            provider="aws",
            project_type="node",
            terraform_config={},
            success=False,
            created_at=datetime.now(UTC),
        )
        assert entry.success is False


class TestSecurityPolicy:
    """Tests for SecurityPolicy model."""

    def test_required_tags_policy(self):
        """Test creating a required tags policy."""
        policy = SecurityPolicy(
            name="Required Tags",
            policy_type="required_tags",
            policy_json={"tags": {"managed_by": "fullrestore"}},
        )
        assert policy.policy_type == "required_tags"
        assert policy.enabled is True

    def test_blocked_resources_policy(self):
        """Test creating a blocked resources policy."""
        policy = SecurityPolicy(
            name="Block Dangerous Resources",
            policy_type="blocked_resources",
            policy_json={"resources": ["aws_iam_user_login_profile"]},
        )
        assert policy.policy_type == "blocked_resources"
        assert "aws_iam_user_login_profile" in policy.policy_json["resources"]

    def test_disabled_policy(self):
        """Test creating a disabled policy."""
        policy = SecurityPolicy(
            name="Old Policy",
            policy_type="checkov_skip",
            policy_json={},
            enabled=False,
        )
        assert policy.enabled is False


class TestContextLakeResult:
    """Tests for ContextLakeResult model."""

    def test_basic_result(self):
        """Test creating a basic result."""
        result = ContextLakeResult(
            provider="digitalocean",
            provider_version="2.34.0",
            repository_url="https://github.com/test/repo",
            branch="main",
        )
        assert result.provider == "digitalocean"
        assert result.provider_version == "2.34.0"
        assert result.branch == "main"

    def test_result_with_all_fields(self):
        """Test creating a full result with all context."""
        result = ContextLakeResult(
            provider="digitalocean",
            provider_version="2.34.0",
            provider_schema={"resources": {}},
            available_resources=["digitalocean_droplet", "digitalocean_app"],
            repository_url="https://github.com/test/repo",
            branch="main",
            repository_analysis={"project_type": "nextjs"},
            detected_services=[{"name": "web", "project_type": "nextjs"}],
            environment_variables=[DetectedEnvVar(name="DATABASE_URL", source="analysis", is_secret=True)],
            deployment_history=[],
            successful_patterns=[],
            security_policies=[
                SecurityPolicy(
                    name="Tags",
                    policy_type="required_tags",
                    policy_json={"tags": {"env": "prod"}},
                )
            ],
            required_tags={"env": "prod"},
            blocked_resources=["dangerous_resource"],
        )

        assert len(result.available_resources) == 2
        assert len(result.environment_variables) == 1
        assert len(result.security_policies) == 1
        assert result.required_tags == {"env": "prod"}

    def test_to_prompt_context_basic(self):
        """Test generating prompt context."""
        result = ContextLakeResult(
            provider="digitalocean",
            provider_version="2.34.0",
            repository_url="https://github.com/test/repo",
            branch="main",
        )

        prompt = result.to_prompt_context()

        assert "digitalocean" in prompt
        assert "2.34.0" in prompt
        assert "https://github.com/test/repo" in prompt
        assert "main" in prompt

    def test_to_prompt_context_with_services(self):
        """Test prompt context includes detected services."""
        result = ContextLakeResult(
            provider="digitalocean",
            provider_version="2.34.0",
            repository_url="https://github.com/test/repo",
            branch="main",
            detected_services=[
                {"name": "web", "project_type": "nextjs"},
                {"name": "api", "project_type": "node"},
            ],
        )

        prompt = result.to_prompt_context()

        assert "Services detected: 2" in prompt
        assert "web: nextjs" in prompt
        assert "api: node" in prompt

    def test_to_prompt_context_with_env_vars(self):
        """Test prompt context includes environment variables."""
        result = ContextLakeResult(
            provider="digitalocean",
            provider_version="2.34.0",
            repository_url="https://github.com/test/repo",
            branch="main",
            environment_variables=[
                DetectedEnvVar(name="DATABASE_URL", source="analysis", is_secret=True),
                DetectedEnvVar(name="NODE_ENV", source="dockerfile", is_secret=False),
            ],
        )

        prompt = result.to_prompt_context()

        assert "Environment Variables" in prompt
        assert "DATABASE_URL" in prompt
        assert "[SECRET]" in prompt
        assert "NODE_ENV" in prompt

    def test_to_prompt_context_with_blocked_resources(self):
        """Test prompt context includes blocked resources warning."""
        result = ContextLakeResult(
            provider="aws",
            provider_version="5.0.0",
            repository_url="https://github.com/test/repo",
            branch="main",
            blocked_resources=["aws_iam_user_login_profile", "aws_iam_access_key"],
        )

        prompt = result.to_prompt_context()

        assert "Blocked Resources (DO NOT USE)" in prompt
        assert "aws_iam_user_login_profile" in prompt
        assert "aws_iam_access_key" in prompt

    def test_to_prompt_context_with_required_tags(self):
        """Test prompt context includes required tags."""
        result = ContextLakeResult(
            provider="digitalocean",
            provider_version="2.34.0",
            repository_url="https://github.com/test/repo",
            branch="main",
            required_tags={"managed_by": "fullrestore", "environment": "production"},
        )

        prompt = result.to_prompt_context()

        assert "Required Tags (MUST apply to all resources)" in prompt
        assert "managed_by: fullrestore" in prompt
        assert "environment: production" in prompt


class TestContextLake:
    """Tests for ContextLake aggregator."""

    @pytest.fixture
    def mock_schema_fetcher(self):
        """Create a mock schema fetcher."""
        fetcher = AsyncMock()
        schema = MagicMock()
        schema.version = "2.34.0"
        schema.resources = {
            "digitalocean_droplet": MagicMock(),
            "digitalocean_app": MagicMock(),
        }
        schema.model_dump = MagicMock(return_value={"version": "2.34.0"})
        fetcher.get_provider_schema.return_value = schema
        return fetcher

    @pytest.fixture
    def mock_repo_provider(self):
        """Create a mock repository context provider."""
        provider = AsyncMock()
        context = MagicMock()
        context.analysis = MagicMock()
        context.analysis.model_dump = MagicMock(return_value={"project_type": "nextjs"})
        context.services = [{"name": "web", "project_type": "nextjs"}]
        context.env_vars = [DetectedEnvVar(name="DATABASE_URL", source="analysis", is_secret=True)]
        provider.get_context.return_value = context
        return provider

    @pytest.fixture
    def mock_history_provider(self):
        """Create a mock history provider."""
        provider = AsyncMock()
        provider.get_history.return_value = [
            DeploymentHistoryEntry(
                deployment_id="deploy-123",
                provider="digitalocean",
                project_type="nextjs",
                terraform_config={"resource": {}},
                success=True,
                created_at=datetime.now(UTC),
            )
        ]
        return provider

    @pytest.fixture
    def mock_policy_provider(self):
        """Create a mock policy provider."""
        provider = AsyncMock()
        provider.get_policies.return_value = [
            SecurityPolicy(
                name="Required Tags",
                policy_type="required_tags",
                policy_json={"tags": {"managed_by": "fullrestore"}},
            )
        ]
        return provider

    @pytest.mark.asyncio
    async def test_build_context_aggregates_all_sources(
        self,
        mock_schema_fetcher,
        mock_repo_provider,
        mock_history_provider,
        mock_policy_provider,
    ):
        """Test that build_context aggregates from all providers."""
        lake = ContextLake(
            schema_fetcher=mock_schema_fetcher,
            repo_provider=mock_repo_provider,
            history_provider=mock_history_provider,
            policy_provider=mock_policy_provider,
        )

        result = await lake.build_context(
            provider="digitalocean",
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
            user_id="user-123",
        )

        # Verify all providers were called
        mock_schema_fetcher.get_provider_schema.assert_called_once_with("digitalocean")
        mock_repo_provider.get_context.assert_called_once_with("owner/repo", "main", "token")
        mock_history_provider.get_history.assert_called_once_with("user-123", "digitalocean")
        mock_policy_provider.get_policies.assert_called_once_with(None)

        # Verify result contains data from all sources
        assert result.provider == "digitalocean"
        assert result.provider_version == "2.34.0"
        assert len(result.available_resources) == 2
        assert len(result.environment_variables) == 1
        assert len(result.deployment_history) == 1
        assert result.required_tags == {"managed_by": "fullrestore"}

    @pytest.mark.asyncio
    async def test_build_context_extracts_blocked_resources(
        self,
        mock_schema_fetcher,
        mock_repo_provider,
        mock_history_provider,
    ):
        """Test that blocked resources are extracted from policies."""
        mock_policy_provider = AsyncMock()
        mock_policy_provider.get_policies.return_value = [
            SecurityPolicy(
                name="Block Resources",
                policy_type="blocked_resources",
                policy_json={"resources": ["dangerous_resource"]},
            )
        ]

        lake = ContextLake(
            schema_fetcher=mock_schema_fetcher,
            repo_provider=mock_repo_provider,
            history_provider=mock_history_provider,
            policy_provider=mock_policy_provider,
        )

        result = await lake.build_context(
            provider="digitalocean",
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
            user_id="user-123",
        )

        assert "dangerous_resource" in result.blocked_resources

    @pytest.mark.asyncio
    async def test_build_context_extracts_successful_patterns(
        self,
        mock_schema_fetcher,
        mock_repo_provider,
        mock_policy_provider,
    ):
        """Test that successful patterns are extracted from history."""
        mock_history_provider = AsyncMock()
        mock_history_provider.get_history.return_value = [
            DeploymentHistoryEntry(
                deployment_id="deploy-1",
                provider="digitalocean",
                project_type="nextjs",
                terraform_config={"pattern": 1},
                success=True,
                created_at=datetime.now(UTC),
            ),
            DeploymentHistoryEntry(
                deployment_id="deploy-2",
                provider="digitalocean",
                project_type="nextjs",
                terraform_config={"pattern": 2},
                success=False,
                created_at=datetime.now(UTC),
            ),
            DeploymentHistoryEntry(
                deployment_id="deploy-3",
                provider="digitalocean",
                project_type="nextjs",
                terraform_config={"pattern": 3},
                success=True,
                created_at=datetime.now(UTC),
            ),
        ]

        lake = ContextLake(
            schema_fetcher=mock_schema_fetcher,
            repo_provider=mock_repo_provider,
            history_provider=mock_history_provider,
            policy_provider=mock_policy_provider,
        )

        result = await lake.build_context(
            provider="digitalocean",
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
            user_id="user-123",
        )

        # Should only include successful patterns
        assert len(result.successful_patterns) == 2
        assert {"pattern": 1} in result.successful_patterns
        assert {"pattern": 3} in result.successful_patterns
        assert {"pattern": 2} not in result.successful_patterns
