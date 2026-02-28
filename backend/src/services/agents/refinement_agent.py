"""Refinement agent for interactive deployment configuration updates.

This agent helps users modify their deployment configuration through
natural language feedback.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext

from src.models.deployment_intent import (
    DeploymentIntent,
    ResourceSpec,
    ScalingConfig,
    ScalingTier,
)
from src.services.agents.base import (
    REFINEMENT_SYSTEM_PROMPT,
    AgentConfig,
    AgentDeps,
)

if TYPE_CHECKING:
    from pydantic_ai.models import Model

logger = logging.getLogger(__name__)


class RefinementAgentDeps(AgentDeps):
    """Dependencies for refinement agent."""

    # Current deployment intent to refine
    current_intent: DeploymentIntent = Field(description="Current deployment intent to refine")

    # User feedback
    feedback: str = Field(description="User feedback/requirements for refinement")

    # Change history for context
    change_history: list[dict[str, Any]] = Field(default_factory=list, description="History of previous changes")


class RefinementResult(BaseModel):
    """Result of refinement operation."""

    success: bool = Field(description="Whether refinement was successful")
    updated_intent: DeploymentIntent | None = Field(default=None, description="Updated deployment intent")
    changes_made: list[str] = Field(default_factory=list, description="List of changes made")
    validation_errors: list[str] = Field(default_factory=list, description="Validation errors if any")
    suggestions: list[str] = Field(default_factory=list, description="Additional suggestions")


def create_refinement_agent(
    model: Model,
    config: AgentConfig,
) -> Agent[RefinementAgentDeps, RefinementResult]:
    """Create and configure the refinement agent.

    Args:
        model: Pydantic AI model instance
        config: Agent configuration

    Returns:
        Configured agent
    """
    agent: Agent[RefinementAgentDeps, RefinementResult] = Agent(
        model=model,
        deps_type=RefinementAgentDeps,
        output_type=RefinementResult,
        system_prompt=REFINEMENT_SYSTEM_PROMPT.format(mode="{deps.mode}"),
    )

    _register_tools(agent)

    return agent


def _register_tools(agent: Agent[RefinementAgentDeps, RefinementResult]) -> None:
    """Register tools on the agent."""

    @agent.tool
    async def update_scaling_config(
        ctx: RunContext[RefinementAgentDeps],
        min_instances: int | None = None,
        max_instances: int | None = None,
        auto_scale: bool | None = None,
    ) -> dict[str, Any]:
        """Update scaling configuration.

        Args:
            min_instances: Minimum number of instances
            max_instances: Maximum number of instances
            auto_scale: Whether auto-scaling is enabled

        Returns:
            Updated scaling configuration
        """
        current = ctx.deps.current_intent.scaling
        updated = ScalingConfig(
            min_instances=min_instances if min_instances is not None else current.min_instances,
            max_instances=max_instances if max_instances is not None else current.max_instances,
            auto_scale=auto_scale if auto_scale is not None else current.auto_scale,
        )

        # Validate
        if updated.min_instances > updated.max_instances:
            return {
                "success": False,
                "error": "min_instances cannot be greater than max_instances",
            }

        return {
            "success": True,
            "scaling": updated.model_dump(),
            "changes": _describe_scaling_changes(current, updated),
        }

    @agent.tool
    async def update_resources(
        ctx: RunContext[RefinementAgentDeps],
        cpu: str | None = None,
        memory: str | None = None,
        storage: str | None = None,
    ) -> dict[str, Any]:
        """Update resource specifications.

        Args:
            cpu: CPU allocation (e.g., '1 vCPU', '2 vCPU')
            memory: Memory allocation (e.g., '512 MB', '2 GB')
            storage: Storage allocation (e.g., '10 GB', '50 GB')

        Returns:
            Updated resource specification
        """
        current = ctx.deps.current_intent.resources
        updated = ResourceSpec(
            cpu=cpu if cpu is not None else current.cpu,
            memory=memory if memory is not None else current.memory,
            storage=storage if storage is not None else current.storage,
        )

        return {
            "success": True,
            "resources": updated.model_dump(),
            "changes": _describe_resource_changes(current, updated),
        }

    @agent.tool
    async def update_region(
        ctx: RunContext[RefinementAgentDeps],
        region: str,
    ) -> dict[str, Any]:
        """Update deployment region.

        Args:
            region: New deployment region (e.g., 'nyc1', 'sfo1')

        Returns:
            Updated region
        """
        old_region = ctx.deps.current_intent.region
        return {
            "success": True,
            "region": region,
            "change": f"Region changed from '{old_region}' to '{region}'",
        }

    @agent.tool
    async def update_scaling_tier(
        ctx: RunContext[RefinementAgentDeps],
        tier: str,
    ) -> dict[str, Any]:
        """Update scaling tier.

        Args:
            tier: New scaling tier (FREE, STARTER, PROFESSIONAL, ENTERPRISE)

        Returns:
            Updated tier information
        """
        try:
            new_tier = ScalingTier(tier.upper())
        except ValueError:
            return {
                "success": False,
                "error": f"Invalid tier: {tier}. Valid options: FREE, STARTER, PROFESSIONAL, ENTERPRISE",
            }

        old_tier = ctx.deps.current_intent.scaling_tier
        return {
            "success": True,
            "scaling_tier": new_tier.value,
            "change": f"Scaling tier changed from '{old_tier.value}' to '{new_tier.value}'",
        }

    @agent.tool
    async def add_environment_variable(
        ctx: RunContext[RefinementAgentDeps],
        key: str,
        is_secret: bool = False,
        is_required: bool = True,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Add a new environment variable.

        Args:
            key: Environment variable name
            is_secret: Whether this is a secret value
            is_required: Whether this variable is required
            description: Optional description

        Returns:
            Updated environment variable list
        """
        current_vars = ctx.deps.current_intent.environment_variables.copy()

        # Check for duplicate
        for var in current_vars:
            if isinstance(var, dict) and var.get("key") == key:
                return {
                    "success": False,
                    "error": f"Environment variable '{key}' already exists",
                }

        new_var = {
            "key": key,
            "classification": "SECRET" if is_secret else "CONFIG",
            "is_required": is_required,
            "description": description,
        }
        current_vars.append(new_var)

        return {
            "success": True,
            "environment_variables": current_vars,
            "change": f"Added environment variable '{key}'",
        }

    @agent.tool
    async def remove_environment_variable(
        ctx: RunContext[RefinementAgentDeps],
        key: str,
    ) -> dict[str, Any]:
        """Remove an environment variable.

        Args:
            key: Environment variable name to remove

        Returns:
            Updated environment variable list
        """
        current_vars = ctx.deps.current_intent.environment_variables.copy()
        original_count = len(current_vars)

        current_vars = [var for var in current_vars if not (isinstance(var, dict) and var.get("key") == key)]

        if len(current_vars) == original_count:
            return {
                "success": False,
                "error": f"Environment variable '{key}' not found",
            }

        return {
            "success": True,
            "environment_variables": current_vars,
            "change": f"Removed environment variable '{key}'",
        }

    @agent.tool
    async def validate_current_config(
        ctx: RunContext[RefinementAgentDeps],
    ) -> dict[str, Any]:
        """Validate the current configuration using BAML.

        Returns:
            Validation result with errors and warnings
        """
        b = ctx.deps.get_baml_client()
        from src.baml_client.types import ValidateDeploymentInput

        intent = ctx.deps.current_intent

        input_obj = ValidateDeploymentInput(
            region=intent.region,
            scaling_tier=intent.scaling_tier.value,
            resources_cpu=intent.resources.cpu,
            resources_memory=intent.resources.memory,
            resources_storage=intent.resources.storage,
            min_instances=intent.scaling.min_instances,
            max_instances=intent.scaling.max_instances,
            auto_scale=intent.scaling.auto_scale,
            build_command=intent.build_command or "",
            output_directory=intent.output_directory or "",
            environment_variables=[
                env.get("key", "") if isinstance(env, dict) else str(env) for env in intent.environment_variables
            ],
            estimated_monthly_cost_usd=intent.estimated_monthly_cost_usd or 0.0,
            target_provider=intent.cloud_provider.value,
            max_monthly_budget_usd=None,
        )

        result = await b.ValidateDeploymentSpec(input=input_obj)
        return {
            "is_valid": result.is_valid,
            "errors": [e.message for e in result.errors],
            "warnings": [w.message for w in result.warnings],
            "suggestions": [s.message for s in result.suggestions],
        }

    @agent.tool
    async def get_current_config_summary(
        ctx: RunContext[RefinementAgentDeps],
    ) -> dict[str, Any]:
        """Get a summary of the current configuration.

        Returns:
            Summary of current deployment intent
        """
        intent = ctx.deps.current_intent
        return {
            "provider": intent.cloud_provider.value,
            "region": intent.region,
            "scaling_tier": intent.scaling_tier.value,
            "resources": intent.resources.model_dump(),
            "scaling": intent.scaling.model_dump(),
            "build_command": intent.build_command,
            "output_directory": intent.output_directory,
            "env_var_count": len(intent.environment_variables),
            "estimated_cost": intent.estimated_monthly_cost_usd,
        }


def _describe_scaling_changes(old: ScalingConfig, new: ScalingConfig) -> list[str]:
    """Describe changes between two scaling configs."""
    changes = []
    if old.min_instances != new.min_instances:
        changes.append(f"min_instances: {old.min_instances} → {new.min_instances}")
    if old.max_instances != new.max_instances:
        changes.append(f"max_instances: {old.max_instances} → {new.max_instances}")
    if old.auto_scale != new.auto_scale:
        changes.append(f"auto_scale: {old.auto_scale} → {new.auto_scale}")
    return changes


def _describe_resource_changes(old: ResourceSpec, new: ResourceSpec) -> list[str]:
    """Describe changes between two resource specs."""
    changes = []
    if old.cpu != new.cpu:
        changes.append(f"cpu: {old.cpu} → {new.cpu}")
    if old.memory != new.memory:
        changes.append(f"memory: {old.memory} → {new.memory}")
    if old.storage != new.storage:
        changes.append(f"storage: {old.storage} → {new.storage}")
    return changes


async def run_refinement_agent(
    deps: RefinementAgentDeps,
    model: Model | None = None,
    config: AgentConfig | None = None,
) -> RefinementResult:
    """Convenience function to run the refinement agent.

    Args:
        deps: Agent dependencies with current intent and feedback
        model: Optional model override
        config: Optional config override

    Returns:
        Refinement result
    """
    if model is None:
        from src.services.agents.factory import get_agent_factory

        factory = get_agent_factory()
        agent = factory.create_refinement_agent()
    else:
        agent = create_refinement_agent(model, config or AgentConfig())

    prompt = f"""
    The user wants to modify their deployment configuration.

    Current configuration summary:
    - Provider: {deps.current_intent.cloud_provider.value}
    - Region: {deps.current_intent.region}
    - Tier: {deps.current_intent.scaling_tier.value}
    - Resources: {deps.current_intent.resources.cpu}, {deps.current_intent.resources.memory}

    User feedback: {deps.feedback}

    Apply the requested changes and validate the result.
    """

    result = await agent.run(prompt, deps=deps)
    return result.output
