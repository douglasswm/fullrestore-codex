"""Intent generation agent using Pydantic AI with BAML tools.

This agent analyzes repository information and generates a DeploymentIntent
using BAML for structured extraction (80% token savings).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from pydantic import Field
from pydantic_ai import Agent, RunContext

from src.models.cloud_provider import CloudProvider
from src.models.deployment_intent import (
    DeploymentIntent,
    ScalingTier,
)
from src.services.agents.base import (
    INTENT_SYSTEM_PROMPT,
    AgentConfig,
    AgentDeps,
)
from src.services.security.scrubber import SecretScrubber

if TYPE_CHECKING:
    from pydantic_ai.models import Model

logger = logging.getLogger(__name__)


class IntentAgentDeps(AgentDeps):
    """Dependencies for intent generation agent."""

    # Repository analysis data
    project_type: str = Field(description="Detected project type (nextjs, express, etc)")
    package_manager: str = Field(description="Package manager (npm, yarn, pnpm)")
    node_version: str | None = Field(default=None, description="Node.js version")
    has_database: bool = Field(default=False, description="Whether database is detected")
    has_docker: bool = Field(default=False, description="Whether Dockerfile exists")
    detected_env_vars: list[dict[str, Any]] = Field(default_factory=list, description="Detected environment variables")
    dependencies: dict[str, str] = Field(default_factory=dict, description="Project dependencies")
    build_command: str | None = Field(default=None, description="Build command")
    output_directory: str | None = Field(default=None, description="Build output directory")

    # Target configuration
    target_provider: CloudProvider = Field(
        default=CloudProvider.DIGITALOCEAN,
        description="Target cloud provider",
    )
    target_tier: ScalingTier = Field(
        default=ScalingTier.STARTER,
        description="Target scaling tier",
    )

    # User requirements
    user_requirements: str | None = Field(default=None, description="Additional user requirements")


def create_intent_agent(
    model: Model,
    config: AgentConfig,
) -> Agent[IntentAgentDeps, DeploymentIntent]:
    """Create and configure the intent generation agent.

    Args:
        model: Pydantic AI model instance
        config: Agent configuration

    Returns:
        Configured agent
    """
    agent: Agent[IntentAgentDeps, DeploymentIntent] = Agent(
        model=model,
        deps_type=IntentAgentDeps,
        output_type=DeploymentIntent,
        system_prompt=INTENT_SYSTEM_PROMPT.format(mode="{deps.mode}"),
    )

    # Register BAML-powered tools
    _register_tools(agent)

    return agent


def _register_tools(agent: Agent[IntentAgentDeps, DeploymentIntent]) -> None:
    """Register tools on the agent."""

    @agent.tool
    async def generate_intent_structure(
        ctx: RunContext[IntentAgentDeps],
    ) -> dict[str, Any]:
        """Generate deployment intent structure using BAML.

        Uses BAML's Schema-Aligned Parsing for 80% token savings
        and automatic JSON repair.
        """
        b = ctx.deps.get_baml_client()
        from src.baml_client.types import GenerateDeploymentIntentInput

        # Scrub sensitive data before sending to LLM
        safe_env_vars = [
            SecretScrubber.scrub(v.get("key", "") if isinstance(v, dict) else str(v))
            for v in ctx.deps.detected_env_vars[:20]
        ]
        safe_deps = [SecretScrubber.scrub(d) for d in list(ctx.deps.dependencies.keys())[:20]]

        input_obj = GenerateDeploymentIntentInput(
            project_type=ctx.deps.project_type,
            package_manager=ctx.deps.package_manager,
            node_version=ctx.deps.node_version,
            has_database=ctx.deps.has_database,
            has_docker=ctx.deps.has_docker,
            detected_env_vars=safe_env_vars,
            dependencies=safe_deps,
            target_provider=ctx.deps.target_provider.value,
            target_tier=ctx.deps.target_tier.value,
        )

        result = await b.GenerateDeploymentIntent(input=input_obj)
        return result.model_dump() if hasattr(result, "model_dump") else dict(result)

    @agent.tool
    async def extract_environment_vars(
        ctx: RunContext[IntentAgentDeps],
        code_snippets: list[str],
    ) -> list[dict[str, Any]]:
        """Extract environment variables from code snippets using BAML.

        Args:
            code_snippets: Source code snippets to analyze

        Returns:
            List of extracted environment variable definitions
        """
        b = ctx.deps.get_baml_client()
        from src.baml_client.types import ExtractEnvVarsInput

        input_obj = ExtractEnvVarsInput(
            code_snippets=code_snippets,
            dockerfile_content=None,
            config_files=[],
        )

        result = await b.ExtractEnvironmentVars(input=input_obj)
        return [
            {
                "key": env.key,
                "source": env.source,
                "is_secret": env.is_secret,
                "suggested_value": env.suggested_value,
                "description": env.description,
                "required": env.required,
            }
            for env in result
        ]

    @agent.tool
    async def get_resource_pricing(
        ctx: RunContext[IntentAgentDeps],
        provider: str,
        resource_type: str,
    ) -> list[dict[str, Any]]:
        """Get pricing information for cloud resources.

        Args:
            provider: Cloud provider (digitalocean, cloudflare)
            resource_type: Type of resource (droplet, worker, database)

        Returns:
            List of pricing options
        """
        from src.services.tools.cognitive import get_resource_pricing as handler

        result = await handler(
            provider=provider,
            resource_type=resource_type,
        )
        return result.get("data", result) if isinstance(result, dict) else result

    @agent.tool
    async def validate_deployment_spec(
        ctx: RunContext[IntentAgentDeps],
        region: str,
        scaling_tier: str,
        resources_cpu: str,
        resources_memory: str,
        resources_storage: str,
        min_instances: int,
        max_instances: int,
        build_command: str,
        output_directory: str,
        estimated_cost: float,
    ) -> dict[str, Any]:
        """Validate a deployment specification using BAML.

        Uses the cheaper Haiku model for validation to save costs.

        Returns:
            Validation result with errors, warnings, and suggestions
        """
        b = ctx.deps.get_baml_client()
        from src.baml_client.types import ValidateDeploymentInput

        input_obj = ValidateDeploymentInput(
            region=region,
            scaling_tier=scaling_tier,
            resources_cpu=resources_cpu,
            resources_memory=resources_memory,
            resources_storage=resources_storage,
            min_instances=min_instances,
            max_instances=max_instances,
            auto_scale=max_instances > min_instances,
            build_command=build_command,
            output_directory=output_directory,
            environment_variables=[
                env.get("key", "") if isinstance(env, dict) else str(env) for env in ctx.deps.detected_env_vars
            ],
            estimated_monthly_cost_usd=estimated_cost,
            target_provider=ctx.deps.target_provider.value,
            max_monthly_budget_usd=None,
        )

        result = await b.ValidateDeploymentSpec(input=input_obj)
        return {
            "is_valid": result.is_valid,
            "errors": [{"severity": e.severity, "field": e.field, "message": e.message} for e in result.errors],
            "warnings": [{"severity": w.severity, "field": w.field, "message": w.message} for w in result.warnings],
            "suggestions": [
                {"severity": s.severity, "field": s.field, "message": s.message} for s in result.suggestions
            ],
            "cost_within_budget": result.cost_within_budget,
            "provider_compatible": result.provider_compatible,
        }


async def run_intent_agent(
    deps: IntentAgentDeps,
    prompt: str | None = None,
    model: Model | None = None,
    config: AgentConfig | None = None,
) -> DeploymentIntent:
    """Convenience function to run the intent agent.

    Args:
        deps: Agent dependencies with repository analysis
        prompt: Optional custom prompt (defaults to standard prompt)
        model: Optional model override
        config: Optional config override

    Returns:
        Generated DeploymentIntent
    """
    if model is None:
        from src.services.agents.factory import get_agent_factory

        factory = get_agent_factory()
        agent = factory.create_intent_agent()
    else:
        agent = create_intent_agent(model, config or AgentConfig())

    default_prompt = f"""
    Analyze the repository and generate a deployment intent for a {deps.project_type} project.
    Target provider: {deps.target_provider.value}
    Target tier: {deps.target_tier.value}

    User requirements: {deps.user_requirements or "Standard deployment"}

    Use the generate_intent_structure tool to create the deployment configuration,
    then validate it with validate_deployment_spec.
    """

    result = await agent.run(prompt or default_prompt, deps=deps)
    return result.output
