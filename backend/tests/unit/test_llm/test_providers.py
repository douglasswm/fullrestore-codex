"""Tests for LLM provider abstraction layer."""

from unittest.mock import MagicMock, patch

import pytest

from src.services.llm.providers import (
    LLMProviderError,
    get_model,
    get_model_name,
)


class TestGetModelName:
    """Tests for get_model_name function."""

    def test_anthropic_model_name(self):
        """Test model name for anthropic provider."""
        settings = MagicMock()
        settings.llm_provider = "anthropic"
        settings.anthropic_model = "claude-sonnet-4-5-20250929"

        result = get_model_name(settings)

        assert result == "anthropic/claude-sonnet-4-5-20250929"

    def test_bedrock_model_name(self):
        """Test model name for bedrock provider."""
        settings = MagicMock()
        settings.llm_provider = "bedrock"
        settings.bedrock_model_id = "anthropic.claude-sonnet-4-5-20250929-v1:0"

        result = get_model_name(settings)

        assert result == "bedrock/anthropic.claude-sonnet-4-5-20250929-v1:0"

    def test_vertexai_model_name(self):
        """Test model name for vertexai provider."""
        settings = MagicMock()
        settings.llm_provider = "vertexai"
        settings.vertexai_model = "claude-sonnet-4-5-20250929@20250929"

        result = get_model_name(settings)

        assert result == "vertexai/claude-sonnet-4-5-20250929@20250929"

    def test_ollama_model_name(self):
        """Test model name for ollama provider."""
        settings = MagicMock()
        settings.llm_provider = "ollama"
        settings.ollama_model = "llama3.1"

        result = get_model_name(settings)

        assert result == "ollama/llama3.1"

    def test_unknown_provider_model_name(self):
        """Test model name for unknown provider."""
        settings = MagicMock()
        settings.llm_provider = "unknown_provider"

        result = get_model_name(settings)

        assert result == "unknown/unknown_provider"


class TestGetModelAnthropic:
    """Tests for get_model with anthropic provider."""

    def test_creates_anthropic_model(self):
        """Test that anthropic model is created correctly."""
        settings = MagicMock()
        settings.llm_provider = "anthropic"
        settings.anthropic_model = "claude-sonnet-4-5-20250929"
        settings.anthropic_api_key = "test-api-key"

        with patch("src.services.llm.providers._get_anthropic_model") as mock_get:
            mock_get.return_value = MagicMock()
            result = get_model(settings)

            mock_get.assert_called_once_with(settings)
            assert result is not None

    def test_missing_api_key_raises_error(self):
        """Test that missing API key raises error."""
        settings = MagicMock()
        settings.llm_provider = "anthropic"
        settings.anthropic_model = "claude-sonnet-4-5-20250929"
        settings.anthropic_api_key = ""

        with pytest.raises(LLMProviderError, match="ANTHROPIC_API_KEY not set"):
            # Need to actually call the internal function
            from src.services.llm.providers import _get_anthropic_model

            _get_anthropic_model(settings)


class TestGetModelBedrock:
    """Tests for get_model with bedrock provider."""

    def test_creates_bedrock_model(self):
        """Test that bedrock model creation is attempted."""
        settings = MagicMock()
        settings.llm_provider = "bedrock"
        settings.bedrock_model_id = "anthropic.claude-sonnet-4-5-20250929-v1:0"
        settings.bedrock_region = "us-east-1"

        with patch("src.services.llm.providers._get_bedrock_model") as mock_get:
            mock_get.return_value = MagicMock()
            result = get_model(settings)

            mock_get.assert_called_once_with(settings)
            assert result is not None


class TestGetModelVertexAI:
    """Tests for get_model with vertexai provider."""

    def test_missing_project_raises_error(self):
        """Test that missing project ID or missing module raises error."""
        settings = MagicMock()
        settings.llm_provider = "vertexai"
        settings.vertexai_model = "claude-sonnet-4-5-20250929@20250929"
        settings.vertexai_project = ""
        settings.vertexai_location = "us-central1"

        # Should raise LLMProviderError for either missing project or missing module
        with pytest.raises(LLMProviderError):
            from src.services.llm.providers import _get_vertexai_model

            _get_vertexai_model(settings)


class TestGetModelOllama:
    """Tests for get_model with ollama provider."""

    def test_creates_ollama_model(self):
        """Test that ollama model creation is attempted."""
        settings = MagicMock()
        settings.llm_provider = "ollama"
        settings.ollama_model = "llama3.1"
        settings.ollama_host = "http://localhost:11434"

        with patch("src.services.llm.providers._get_ollama_model") as mock_get:
            mock_get.return_value = MagicMock()
            result = get_model(settings)

            mock_get.assert_called_once_with(settings)
            assert result is not None


class TestGetModelUnsupported:
    """Tests for unsupported provider handling."""

    def test_unsupported_provider_raises_error(self):
        """Test that unsupported provider raises error."""
        settings = MagicMock()
        settings.llm_provider = "unsupported_provider"

        with pytest.raises(LLMProviderError, match="Unsupported LLM provider"):
            get_model(settings)
