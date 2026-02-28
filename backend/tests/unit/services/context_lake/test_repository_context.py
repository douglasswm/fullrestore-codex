"""Tests for Repository Context Provider."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.services.context_lake.repository_context import (
    RepositoryContext,
    RepositoryContextProvider,
)


class TestRepositoryContextProvider:
    """Tests for RepositoryContextProvider."""

    @pytest.fixture
    def mock_analysis_service(self):
        """Create a mock analysis service."""
        service = AsyncMock()
        return service

    @pytest.fixture
    def provider(self, mock_analysis_service):
        """Create a RepositoryContextProvider with mock service."""
        return RepositoryContextProvider(mock_analysis_service)

    @pytest.mark.asyncio
    async def test_get_context_basic(self, provider, mock_analysis_service):
        """Test getting context from a basic repository."""
        # Setup mock analysis result matching real AnalysisResult fields
        analysis = MagicMock()
        analysis.project_type = "nextjs"
        analysis.framework_version = "Next.js 14"
        analysis.detected_env_vars = ["DATABASE_URL", "NODE_ENV"]
        analysis.environment_variables = None
        analysis.monorepo_analysis = None
        analysis.build_command = "npm run build"
        analysis.output_directory = ".next"
        analysis.node_version = "20.0.0"
        analysis.package_manager = "npm"
        analysis.has_database = False
        analysis.has_docker = True

        mock_analysis_service.analyze_repository.return_value = analysis

        # Call the provider
        context = await provider.get_context(
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
        )

        # Verify analysis was called
        mock_analysis_service.analyze_repository.assert_called_once_with(
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
        )

        # Verify context
        assert isinstance(context, RepositoryContext)
        assert context.analysis is analysis
        assert len(context.services) == 1
        # name is derived from project_type (not repo_metadata which doesn't exist on AnalysisResult)
        assert context.services[0]["name"] == "nextjs"
        assert context.services[0]["project_type"] == "nextjs"
        assert context.services[0]["framework_version"] == "Next.js 14"
        assert context.services[0]["build_command"] == "npm run build"
        assert context.services[0]["node_version"] == "20.0.0"
        assert context.services[0]["has_docker"] is True

    @pytest.mark.asyncio
    async def test_get_context_extracts_env_vars(self, provider, mock_analysis_service):
        """Test that env vars are extracted and classified."""
        analysis = MagicMock()
        analysis.project_type = "node"
        analysis.detected_env_vars = [
            "DATABASE_URL",
            "API_KEY",
            "NODE_ENV",
            "PORT",
            "SECRET_TOKEN",
        ]
        analysis.environment_variables = None
        analysis.monorepo_analysis = None
        analysis.repo_metadata = {"name": "app"}
        mock_analysis_service.analyze_repository.return_value = analysis

        context = await provider.get_context(
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
        )

        # Check env vars are extracted
        assert len(context.env_vars) == 5

        # Find specific vars and check classification
        env_map = {e.name: e for e in context.env_vars}

        assert env_map["API_KEY"].is_secret is True
        assert env_map["SECRET_TOKEN"].is_secret is True
        assert env_map["NODE_ENV"].is_secret is False
        assert env_map["PORT"].is_secret is False

    @pytest.mark.asyncio
    async def test_get_context_monorepo(self, provider, mock_analysis_service):
        """Test getting context from a monorepo."""
        # Setup mock services
        service1 = MagicMock()
        service1.name = "frontend"
        service1.project_type = "nextjs"

        service2 = MagicMock()
        service2.name = "api"
        service2.project_type = "node"

        # Setup mock monorepo analysis
        monorepo_analysis = MagicMock()
        monorepo_analysis.services = [service1, service2]

        analysis = MagicMock()
        analysis.project_type = "unknown"
        analysis.detected_env_vars = []
        analysis.environment_variables = None
        analysis.monorepo_analysis = monorepo_analysis
        mock_analysis_service.analyze_repository.return_value = analysis

        context = await provider.get_context(
            repo_full_name="owner/monorepo",
            branch="main",
            access_token="token",
        )

        # Should extract all services from monorepo
        assert len(context.services) == 2
        assert context.services[0].name == "frontend"
        assert context.services[1].name == "api"

    @pytest.mark.asyncio
    async def test_get_context_handles_none_analysis(self, provider, mock_analysis_service):
        """Test handling when analysis returns None."""
        mock_analysis_service.analyze_repository.return_value = None

        context = await provider.get_context(
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
        )

        assert context.analysis is None
        assert context.services == []
        assert context.env_vars == []

    def test_is_secret_name_identifies_secrets(self, provider):
        """Test secret detection by name patterns."""
        # Should be classified as secrets
        assert provider._is_secret_name("API_KEY") is True
        assert provider._is_secret_name("DATABASE_PASSWORD") is True
        assert provider._is_secret_name("SECRET_TOKEN") is True
        assert provider._is_secret_name("PRIVATE_KEY") is True
        assert provider._is_secret_name("AWS_ACCESS_KEY") is True
        assert provider._is_secret_name("AUTH_TOKEN") is True
        assert provider._is_secret_name("github_api_key") is True  # Case insensitive

        # Should not be classified as secrets
        assert provider._is_secret_name("NODE_ENV") is False
        assert provider._is_secret_name("PORT") is False
        assert provider._is_secret_name("DATABASE_HOST") is False
        assert provider._is_secret_name("LOG_LEVEL") is False

    @pytest.mark.asyncio
    async def test_get_context_handles_object_env_vars(self, provider, mock_analysis_service):
        """Test handling env vars as objects (DetectedEnvVar style)."""
        # Create mock env var objects using spec to control which attributes exist
        # env1 uses 'name' attribute - must use configure_mock for 'name' since it's special
        env1 = MagicMock(spec=["name", "source_file"])
        env1.configure_mock(name="DATABASE_URL")
        env1.source_file = ".env.example"

        # env2 also uses 'name' attribute
        env2 = MagicMock(spec=["name", "source_file"])
        env2.configure_mock(name="API_KEY")
        env2.source_file = "dockerfile"

        analysis = MagicMock()
        analysis.project_type = "node"
        analysis.detected_env_vars = [env1, env2]
        analysis.environment_variables = None
        analysis.monorepo_analysis = None
        analysis.repo_metadata = {"name": "app"}
        mock_analysis_service.analyze_repository.return_value = analysis

        context = await provider.get_context(
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
        )

        # Both should be handled
        assert len(context.env_vars) == 2

        env_map = {e.name: e for e in context.env_vars}
        assert "DATABASE_URL" in env_map
        assert "API_KEY" in env_map
        assert env_map["DATABASE_URL"].source == ".env.example"
        assert env_map["API_KEY"].source == "dockerfile"

    @pytest.mark.asyncio
    async def test_get_context_deduplicates_env_vars(self, provider, mock_analysis_service):
        """Test that duplicate env vars are removed."""
        analysis = MagicMock()
        analysis.project_type = "node"
        analysis.detected_env_vars = ["DATABASE_URL", "NODE_ENV"]
        analysis.environment_variables = ["DATABASE_URL", "PORT"]  # DATABASE_URL is duplicate
        analysis.monorepo_analysis = None
        analysis.repo_metadata = {"name": "app"}
        mock_analysis_service.analyze_repository.return_value = analysis

        context = await provider.get_context(
            repo_full_name="owner/repo",
            branch="main",
            access_token="token",
        )

        # Should have 3 unique vars, not 4
        env_names = [e.name for e in context.env_vars]
        assert len(env_names) == 3
        assert env_names.count("DATABASE_URL") == 1
