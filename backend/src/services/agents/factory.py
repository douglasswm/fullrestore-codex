"""Agent factory for creating configured Pydantic AI agents.

Creates agents with the appropriate LLM provider based on settings.

Context Lake Architecture:
- create_orchestrator_agent(): Agentic orchestrator for chat deployment flow
- create_terraform_agent(): Primary agent for generating Terraform HCL
- create_deployment_agent(): Agent for deployment execution
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from src.config.settings import Settings, get_settings
from src.services.agents.base import AgentConfig
from src.services.llm import LLMProviderError, get_model, get_model_name

if TYPE_CHECKING:
    from pydantic_ai import Agent

    from src.services.agents.deployment_agent_pydantic import (
        DeploymentAgentDeps,
        DeploymentAgentResult,
    )
    from src.services.agents.orchestrator_agent import OrchestratorDeps
    from src.services.agents.terraform_agent import (
        TerraformAgentDeps,
        TerraformAgentResult,
    )

logger = logging.getLogger(__name__)


class AgentFactoryError(Exception):
    """Error from agent factory."""


class AgentFactory:
    """Factory for creating Pydantic AI agents with configured providers.

    Usage:
        factory = AgentFactory()
        terraform_agent = factory.create_terraform_agent()
        result = await terraform_agent.run(prompt, deps=deps)
    """

    def __init__(
        self,
        settings: Settings | None = None,
        config: AgentConfig | None = None,
    ) -> None:
        """Initialize the agent factory.

        Args:
            settings: Application settings (defaults to get_settings())
            config: Agent configuration (defaults to AgentConfig())
        """
        self.settings = settings or get_settings()
        self.config = config or AgentConfig()
        self._model: Any = None

    @property
    def model(self) -> Any:
        """Lazily load the LLM model."""
        if self._model is None:
            try:
                self._model = get_model(self.settings)
                logger.info("Loaded LLM model: %s", get_model_name(self.settings))
            except LLMProviderError as e:
                logger.error("Failed to load LLM model: %s", e)
                raise AgentFactoryError(f"Failed to create LLM model: {e}") from e
        return self._model

    def create_deployment_agent(
        self,
    ) -> Agent[DeploymentAgentDeps, DeploymentAgentResult]:
        """Create a deployment execution agent.

        Note: This agent requires APPLY mode for actual infrastructure changes.

        Returns:
            Configured Pydantic AI agent for deployment
        """
        from src.services.agents.deployment_agent_pydantic import (
            create_deployment_agent,
        )

        return create_deployment_agent(self.model, self.config)

    def create_terraform_agent(
        self,
    ) -> Agent[TerraformAgentDeps, TerraformAgentResult]:
        """Create a Terraform generation agent.

        This agent generates Terraform HCL directly from Context Lake data,
        replacing the synthesizer-based approach.

        Returns:
            Configured Pydantic AI agent for Terraform generation
        """
        from src.services.agents.terraform_agent import create_terraform_agent

        return create_terraform_agent(self.model, self.config)

    def create_orchestrator_agent(self) -> Agent[OrchestratorDeps, str]:
        """Create the chat orchestrator agent.

        This agent decides what to do for each user message: converse,
        build context, generate plan, generate terraform, or ask questions.

        Returns:
            Configured Pydantic AI orchestrator agent
        """
        from src.services.agents.orchestrator_agent import (
            create_orchestrator_agent,
        )

        return create_orchestrator_agent(self.model, self.config)


# Singleton factory instance
_factory: AgentFactory | None = None


def get_agent_factory() -> AgentFactory:
    """Get the singleton agent factory instance.

    Returns:
        AgentFactory instance
    """
    global _factory
    if _factory is None:
        _factory = AgentFactory()
    return _factory


def reset_agent_factory() -> None:
    """Reset the singleton factory (useful for testing)."""
    global _factory
    _factory = None
