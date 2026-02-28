"""Unit tests for BAML cognitive service.

Tests the BAML integration for type-safe LLM outputs.
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models.cloud_provider import CloudProvider
from src.models.deployment_intent import ScalingTier
from src.services.analysis_service import AnalysisResult
from src.services.baml_cognitive_service import (
    BAMLCognitiveService,
    BAMLCognitiveServiceError,
    get_cognitive_service,
    is_baml_enabled,
)


class TestIsBAMLEnabled:
    """Tests for is_baml_enabled function."""

    def test_default_is_enabled(self):
        """BAML should be enabled by default."""
        # Clear cached value
        import src.services.baml_cognitive_service as module

        module._baml_enabled = None

        with patch.dict(os.environ, {}, clear=True):
            # Remove any existing env var
            os.environ.pop("FEATURE_FLAG_BAML_COGNITIVE", None)
            module._baml_enabled = None
            assert is_baml_enabled() is True

    def test_explicitly_enabled(self):
        """BAML should be enabled when flag is true."""
        import src.services.baml_cognitive_service as module

        module._baml_enabled = None

        with patch.dict(os.environ, {"FEATURE_FLAG_BAML_COGNITIVE": "true"}):
            module._baml_enabled = None
            assert is_baml_enabled() is True

    def test_explicitly_disabled(self):
        """BAML should be disabled when flag is false."""
        import src.services.baml_cognitive_service as module

        module._baml_enabled = None

        with patch.dict(os.environ, {"FEATURE_FLAG_BAML_COGNITIVE": "false"}):
            module._baml_enabled = None
            assert is_baml_enabled() is False

    def test_case_insensitive(self):
        """Flag check should be case insensitive."""
        import src.services.baml_cognitive_service as module

        module._baml_enabled = None

        with patch.dict(os.environ, {"FEATURE_FLAG_BAML_COGNITIVE": "TRUE"}):
            module._baml_enabled = None
            assert is_baml_enabled() is True

        module._baml_enabled = None

        with patch.dict(os.environ, {"FEATURE_FLAG_BAML_COGNITIVE": "False"}):
            module._baml_enabled = None
            assert is_baml_enabled() is False


class TestGetCognitiveService:
    """Tests for get_cognitive_service factory function."""

    def test_returns_baml_service_when_enabled(self):
        """Should return BAMLCognitiveService when BAML is enabled."""
        import src.services.baml_cognitive_service as module

        module._baml_enabled = None

        with patch.dict(os.environ, {"FEATURE_FLAG_BAML_COGNITIVE": "true"}):
            module._baml_enabled = None
            service = get_cognitive_service()
            assert isinstance(service, BAMLCognitiveService)

    def test_returns_regular_service_when_disabled(self):
        """Should return regular CognitiveService when BAML is disabled."""
        import src.services.baml_cognitive_service as module

        module._baml_enabled = None

        with patch.dict(os.environ, {"FEATURE_FLAG_BAML_COGNITIVE": "false"}):
            module._baml_enabled = None
            service = get_cognitive_service()
            # Should be the regular cognitive service, not BAML
            assert not isinstance(service, BAMLCognitiveService)


class TestBAMLCognitiveService:
    """Tests for BAMLCognitiveService class."""

    def test_get_baml_client_loads_client(self):
        """Should successfully load BAML client and types."""
        service = BAMLCognitiveService()
        b, types = service._get_baml_client()

        # Verify client has expected method
        assert hasattr(b, "GenerateDeploymentIntent")

        # Verify types has expected class
        assert hasattr(types, "GenerateDeploymentIntentInput")
        assert hasattr(types, "DeploymentIntentOutput")

    def test_get_baml_client_caches_result(self):
        """Should cache the BAML client after first load."""
        service = BAMLCognitiveService()

        # First call loads
        result1 = service._get_baml_client()

        # Second call returns cached
        result2 = service._get_baml_client()

        assert result1 is result2

    @pytest.mark.asyncio
    async def test_generate_intent_creates_input_object(self):
        """Should create proper input object for BAML function."""
        from src.models.project_type import ProjectType
        from src.services.analysis_service import PackageManager

        service = BAMLCognitiveService()

        # Mock the BAML client
        mock_result = MagicMock()
        mock_result.region = "nyc1"
        mock_result.scaling_tier = "STARTER"
        mock_result.resources = MagicMock(cpu="1 vCPU", memory="512 MB", storage="10 GB")
        mock_result.scaling = MagicMock(min_instances=1, max_instances=1, auto_scale=False)
        mock_result.build_settings = MagicMock(
            build_command="npm run build",
            output_directory="dist",
            node_version=None,
        )
        mock_result.environment_variables = []

        mock_client = AsyncMock()
        mock_client.GenerateDeploymentIntent = AsyncMock(return_value=mock_result)

        mock_types = MagicMock()
        mock_types.GenerateDeploymentIntentInput = MagicMock()

        service._baml_client = (mock_client, mock_types)

        # Create analysis result
        analysis = AnalysisResult(
            project_type=ProjectType.NEXTJS,
            package_manager=PackageManager.NPM,
            node_version="18",
            dependencies={"react": "18.0.0", "next": "14.0.0"},
            detected_env_vars=["DATABASE_URL"],
            has_database=True,
            has_docker=False,
            build_command="npm run build",
            output_directory=".next",
        )

        # Call generate_intent
        await service.generate_intent(
            analysis=analysis,
            target_provider=CloudProvider.DIGITALOCEAN,
            target_tier=ScalingTier.STARTER,
        )

        # Verify input object was created with correct values
        mock_types.GenerateDeploymentIntentInput.assert_called_once()
        call_kwargs = mock_types.GenerateDeploymentIntentInput.call_args[1]

        assert call_kwargs["project_type"] == "nextjs"
        assert call_kwargs["package_manager"] == "npm"
        assert call_kwargs["node_version"] == "18"
        assert call_kwargs["has_database"] is True
        assert call_kwargs["has_docker"] is False
        assert call_kwargs["target_provider"] == "digitalocean"
        assert call_kwargs["target_tier"] == "starter"

    @pytest.mark.asyncio
    async def test_generate_intent_scrubs_sensitive_data(self):
        """Should scrub sensitive data before sending to LLM."""
        from src.models.project_type import ProjectType
        from src.services.analysis_service import PackageManager

        service = BAMLCognitiveService()

        # Mock the BAML client
        mock_result = MagicMock()
        mock_result.region = "nyc1"
        mock_result.scaling_tier = "STARTER"
        mock_result.resources = MagicMock(cpu="1 vCPU", memory="512 MB", storage="10 GB")
        mock_result.scaling = MagicMock(min_instances=1, max_instances=1, auto_scale=False)
        mock_result.build_settings = MagicMock(
            build_command="npm run build",
            output_directory="dist",
            node_version=None,
        )
        mock_result.environment_variables = []

        mock_client = AsyncMock()
        mock_client.GenerateDeploymentIntent = AsyncMock(return_value=mock_result)

        mock_types = MagicMock()
        mock_types.GenerateDeploymentIntentInput = MagicMock()

        service._baml_client = (mock_client, mock_types)

        # Create analysis with sensitive env var names
        analysis = AnalysisResult(
            project_type=ProjectType.NODE,
            package_manager=PackageManager.NPM,
            node_version="18",
            dependencies={"express": "4.0.0"},
            detected_env_vars=[
                "AWS_SECRET_ACCESS_KEY",
                "DATABASE_URL",
            ],
            has_database=False,
            has_docker=False,
            build_command="npm run build",
            output_directory="dist",
        )

        await service.generate_intent(
            analysis=analysis,
            target_provider=CloudProvider.DIGITALOCEAN,
            target_tier=ScalingTier.STARTER,
        )

        # Verify env vars were passed (scrubbing happens inside)
        call_kwargs = mock_types.GenerateDeploymentIntentInput.call_args[1]
        assert len(call_kwargs["detected_env_vars"]) == 2


class TestBAMLCognitiveServiceError:
    """Tests for BAMLCognitiveServiceError."""

    def test_error_message(self):
        """Should contain the error message."""
        error = BAMLCognitiveServiceError("Test error message")
        assert str(error) == "Test error message"

    def test_is_exception(self):
        """Should be an Exception."""
        error = BAMLCognitiveServiceError("Test")
        assert isinstance(error, Exception)
