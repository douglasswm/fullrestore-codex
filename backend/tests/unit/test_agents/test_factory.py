"""Tests for agent factory."""

from unittest.mock import MagicMock, patch

import pytest

from src.services.agents.base import AgentConfig
from src.services.agents.factory import (
    AgentFactory,
    AgentFactoryError,
    get_agent_factory,
    reset_agent_factory,
)


class TestAgentFactory:
    """Tests for AgentFactory class."""

    def test_init_with_default_settings(self):
        """Test factory initialization with default settings."""
        with patch("src.services.agents.factory.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                llm_provider="anthropic",
                anthropic_api_key="test-key",
                anthropic_model="claude-sonnet-4-5-20250929",
            )

            factory = AgentFactory()

            assert factory.settings is not None
            assert factory.config is not None

    def test_init_with_custom_config(self):
        """Test factory initialization with custom config."""
        with patch("src.services.agents.factory.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock()

            custom_config = AgentConfig(max_iterations=5)
            factory = AgentFactory(config=custom_config)

            assert factory.config.max_iterations == 5

    def test_model_property_lazy_loads(self):
        """Test that model is lazy loaded."""
        with patch("src.services.agents.factory.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                llm_provider="anthropic",
                anthropic_api_key="test-key",
                anthropic_model="claude-sonnet-4-5-20250929",
            )
            with patch("src.services.agents.factory.get_model") as mock_get_model:
                mock_get_model.return_value = MagicMock()

                factory = AgentFactory()
                # Model should not be loaded yet
                assert factory._model is None

                # Access model property
                _ = factory.model

                # Now it should be loaded
                mock_get_model.assert_called_once()

    def test_model_property_caches(self):
        """Test that model is cached after first access."""
        with patch("src.services.agents.factory.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                llm_provider="anthropic",
                anthropic_api_key="test-key",
                anthropic_model="claude-sonnet-4-5-20250929",
            )
            with patch("src.services.agents.factory.get_model") as mock_get_model:
                mock_model = MagicMock()
                mock_get_model.return_value = mock_model

                factory = AgentFactory()

                # Access twice
                model1 = factory.model
                model2 = factory.model

                # Should only call get_model once
                assert mock_get_model.call_count == 1
                assert model1 is model2

    def test_model_raises_on_provider_error(self):
        """Test that LLMProviderError is converted to AgentFactoryError."""
        from src.services.llm.providers import LLMProviderError

        with patch("src.services.agents.factory.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                llm_provider="anthropic",
                anthropic_api_key="",  # Missing key
            )
            with patch("src.services.agents.factory.get_model") as mock_get_model:
                mock_get_model.side_effect = LLMProviderError("API key missing")

                factory = AgentFactory()

                with pytest.raises(AgentFactoryError, match="Failed to create LLM model"):
                    _ = factory.model

    def test_create_intent_agent(self):
        """Test creating intent agent."""
        with patch("src.services.agents.factory.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                llm_provider="anthropic",
                anthropic_api_key="test-key",
                anthropic_model="claude-sonnet-4-5-20250929",
            )
            with patch("src.services.agents.factory.get_model") as mock_get_model:
                mock_get_model.return_value = MagicMock()
                with patch("src.services.agents.intent_agent.create_intent_agent") as mock_create:
                    mock_create.return_value = MagicMock()

                    factory = AgentFactory()
                    agent = factory.create_intent_agent()

                    assert agent is not None
                    mock_create.assert_called_once()

    def test_create_refinement_agent(self):
        """Test creating refinement agent."""
        with patch("src.services.agents.factory.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                llm_provider="anthropic",
                anthropic_api_key="test-key",
                anthropic_model="claude-sonnet-4-5-20250929",
            )
            with patch("src.services.agents.factory.get_model") as mock_get_model:
                mock_get_model.return_value = MagicMock()
                with patch("src.services.agents.refinement_agent.create_refinement_agent") as mock_create:
                    mock_create.return_value = MagicMock()

                    factory = AgentFactory()
                    agent = factory.create_refinement_agent()

                    assert agent is not None
                    mock_create.assert_called_once()

    def test_create_deployment_agent(self):
        """Test creating deployment agent."""
        with patch("src.services.agents.factory.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(
                llm_provider="anthropic",
                anthropic_api_key="test-key",
                anthropic_model="claude-sonnet-4-5-20250929",
            )
            with patch("src.services.agents.factory.get_model") as mock_get_model:
                mock_get_model.return_value = MagicMock()
                with patch("src.services.agents.deployment_agent_pydantic.create_deployment_agent") as mock_create:
                    mock_create.return_value = MagicMock()

                    factory = AgentFactory()
                    agent = factory.create_deployment_agent()

                    assert agent is not None
                    mock_create.assert_called_once()


class TestSingletonFactory:
    """Tests for singleton factory functions."""

    def setup_method(self):
        """Reset singleton before each test."""
        reset_agent_factory()

    def test_get_agent_factory_returns_singleton(self):
        """Test that get_agent_factory returns the same instance."""
        with patch("src.services.agents.factory.AgentFactory") as mock_factory_class:
            mock_factory_class.return_value = MagicMock()

            factory1 = get_agent_factory()
            factory2 = get_agent_factory()

            # Should only create one instance
            assert mock_factory_class.call_count == 1
            assert factory1 is factory2

    def test_reset_agent_factory_clears_singleton(self):
        """Test that reset_agent_factory clears the singleton."""
        with patch("src.services.agents.factory.AgentFactory") as mock_factory_class:
            mock_factory_class.return_value = MagicMock()

            get_agent_factory()
            reset_agent_factory()
            get_agent_factory()

            # Should create two instances
            assert mock_factory_class.call_count == 2
