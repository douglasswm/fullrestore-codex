"""Deployment execution agent using Pydantic AI.

This agent executes infrastructure changes using Terraform/OpenTofu.
Requires APPLY mode for actual infrastructure modifications.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext

from src.services.agents.base import (
    DEPLOYMENT_SYSTEM_PROMPT,
    AgentConfig,
    AgentDeps,
)

if TYPE_CHECKING:
    from pydantic_ai.models import Model

    from src.models.deployment_intent import DeploymentIntent

logger = logging.getLogger(__name__)


class DeploymentAgentDeps(AgentDeps):
    """Dependencies for deployment agent."""

    # Deployment configuration
    intent: DeploymentIntent = Field(description="Deployment intent to execute")
    compiled_terraform: dict[str, Any] = Field(description="Compiled Terraform/OpenTofu configuration")
    sandbox_id: str | None = Field(default=None, description="Sandbox ID for execution")

    # Provider credentials (redacted for safety)
    provider_credentials_available: bool = Field(
        default=False, description="Whether provider credentials are configured"
    )


class DeploymentAgentResult(BaseModel):
    """Result of deployment execution."""

    success: bool = Field(description="Whether deployment was successful")
    phase: str = Field(description="Final phase reached (PLAN, APPLY, etc)")
    resources_created: int = Field(default=0, description="Number of resources created")
    resources_modified: int = Field(default=0, description="Number of resources modified")
    resources_destroyed: int = Field(default=0, description="Number of resources destroyed")
    live_urls: dict[str, str] = Field(default_factory=dict, description="Live URLs for deployed resources")
    terraform_output: str | None = Field(default=None, description="Terraform output summary")
    errors: list[str] = Field(default_factory=list, description="Error messages")
    warnings: list[str] = Field(default_factory=list, description="Warning messages")


def create_deployment_agent(
    model: Model,
    config: AgentConfig,
) -> Agent[DeploymentAgentDeps, DeploymentAgentResult]:
    """Create and configure the deployment agent.

    Args:
        model: Pydantic AI model instance
        config: Agent configuration

    Returns:
        Configured agent
    """
    agent: Agent[DeploymentAgentDeps, DeploymentAgentResult] = Agent(
        model=model,
        deps_type=DeploymentAgentDeps,
        output_type=DeploymentAgentResult,
        system_prompt=DEPLOYMENT_SYSTEM_PROMPT.format(mode="{deps.mode}"),
    )

    _register_tools(agent)

    return agent


def _register_tools(agent: Agent[DeploymentAgentDeps, DeploymentAgentResult]) -> None:
    """Register tools on the agent."""

    @agent.tool
    async def terraform_plan(
        ctx: RunContext[DeploymentAgentDeps],
    ) -> dict[str, Any]:
        """Preview infrastructure changes with terraform plan.

        This tool is available in both PLAN and APPLY modes.

        Returns:
            Plan output showing what would be created/modified/destroyed
        """
        from src.services.tools.execution import terraform_plan as plan_handler

        result = await plan_handler(
            terraform_json=ctx.deps.compiled_terraform,
            sandbox_id=ctx.deps.sandbox_id,
        )

        return {
            "success": result.get("success", False),
            "plan_output": result.get("output", ""),
            "resources_to_create": result.get("to_create", 0),
            "resources_to_modify": result.get("to_modify", 0),
            "resources_to_destroy": result.get("to_destroy", 0),
            "errors": result.get("errors", []),
        }

    @agent.tool
    async def terraform_apply(
        ctx: RunContext[DeploymentAgentDeps],
        auto_approve: bool = True,
    ) -> dict[str, Any]:
        """Apply infrastructure changes with terraform apply.

        IMPORTANT: This tool requires APPLY mode. It will fail in PLAN mode.

        Args:
            auto_approve: Skip interactive approval (default: True)

        Returns:
            Apply output showing created/modified/destroyed resources
        """
        if ctx.deps.mode != "APPLY":
            return {
                "success": False,
                "error": "terraform_apply requires APPLY mode. Current mode: PLAN",
                "suggestion": "Switch to APPLY mode to execute infrastructure changes",
            }

        if not ctx.deps.provider_credentials_available:
            return {
                "success": False,
                "error": "Provider credentials not configured",
                "suggestion": "Configure cloud provider credentials before applying",
            }

        from src.services.tools.execution import terraform_apply as apply_handler

        result = await apply_handler(
            terraform_json=ctx.deps.compiled_terraform,
            sandbox_id=ctx.deps.sandbox_id,
            auto_approve=auto_approve,
        )

        return {
            "success": result.get("success", False),
            "apply_output": result.get("output", ""),
            "resources_created": result.get("created", 0),
            "resources_modified": result.get("modified", 0),
            "resources_destroyed": result.get("destroyed", 0),
            "outputs": result.get("outputs", {}),
            "errors": result.get("errors", []),
        }

    @agent.tool
    async def parse_existing_infrastructure(
        ctx: RunContext[DeploymentAgentDeps],
        terraform_state: str,
    ) -> dict[str, Any]:
        """Parse existing Terraform state using BAML.

        Args:
            terraform_state: Content of terraform.tfstate file

        Returns:
            Parsed infrastructure information
        """
        b = ctx.deps.get_baml_client()
        from src.baml_client.types import ParseInfrastructureInput

        input_obj = ParseInfrastructureInput(
            terraform_files=[terraform_state],
            docker_compose=None,
            terraform_state=terraform_state,
        )

        result = await b.ParseExistingInfrastructure(input=input_obj)
        return {
            "provider": result.provider,
            "resources": [
                {
                    "name": r.name,
                    "type": r.type,
                    "provider": r.provider,
                    "configuration": r.configuration,
                    "estimated_cost": r.estimated_monthly_cost_usd,
                }
                for r in result.resources
            ],
            "detected_services": [
                {"name": s.name, "type": s.type, "version": s.version} for s in result.detected_services
            ],
            "total_monthly_cost_usd": result.total_monthly_cost_usd,
            "notes": result.notes,
        }

    @agent.tool
    async def check_resource_status(
        ctx: RunContext[DeploymentAgentDeps],
        resource_id: str,
        resource_type: str,
    ) -> dict[str, Any]:
        """Check the status of a deployed resource.

        Args:
            resource_id: Resource identifier
            resource_type: Type of resource (droplet, app, database, etc)

        Returns:
            Current status of the resource
        """
        from src.services.tools.cognitive import check_resource_status as handler

        result = await handler(
            resource_id=resource_id,
            resource_type=resource_type,
            provider=ctx.deps.intent.cloud_provider.value,
        )

        return {
            "resource_id": resource_id,
            "status": result.get("status", "unknown"),
            "health": result.get("health", "unknown"),
            "ip_address": result.get("ip_address"),
            "url": result.get("url"),
            "created_at": result.get("created_at"),
        }

    @agent.tool
    async def get_deployment_outputs(
        ctx: RunContext[DeploymentAgentDeps],
    ) -> dict[str, Any]:
        """Get outputs from the Terraform state after apply.

        Returns:
            Terraform outputs including URLs and resource IDs
        """
        from src.services.tools.execution import get_terraform_outputs as handler

        result = await handler(
            sandbox_id=ctx.deps.sandbox_id,
        )

        # Extract live URLs from outputs
        live_urls = {}
        outputs = result.get("outputs", {})
        for key, value in outputs.items():
            if "url" in key.lower() or "endpoint" in key.lower():
                live_urls[key] = value.get("value", value) if isinstance(value, dict) else value

        return {
            "outputs": outputs,
            "live_urls": live_urls,
        }

    @agent.tool
    async def diagnose_error(
        ctx: RunContext[DeploymentAgentDeps],
        error_message: str,
    ) -> dict[str, Any]:
        """Diagnose a Terraform error and suggest fixes.

        Args:
            error_message: Error message from Terraform

        Returns:
            Diagnosis with suggested fixes
        """
        from src.services.tools.cognitive import get_error_diagnosis as handler

        result = await handler(
            error_message=error_message,
            context={
                "provider": ctx.deps.intent.cloud_provider.value,
                "region": ctx.deps.intent.region,
            },
        )

        return {
            "diagnosis": result.get("diagnosis", ""),
            "suggested_fixes": result.get("suggested_fixes", []),
            "is_recoverable": result.get("is_recoverable", False),
        }


async def run_deployment_agent(
    deps: DeploymentAgentDeps,
    model: Model | None = None,
    config: AgentConfig | None = None,
) -> DeploymentAgentResult:
    """Convenience function to run the deployment agent.

    Args:
        deps: Agent dependencies with deployment configuration
        model: Optional model override
        config: Optional config override

    Returns:
        Deployment result
    """
    if model is None:
        from src.services.agents.factory import get_agent_factory

        factory = get_agent_factory()
        agent = factory.create_deployment_agent()
    else:
        agent = create_deployment_agent(model, config or AgentConfig())

    mode_instruction = (
        "Execute the full deployment including terraform apply."
        if deps.mode == "APPLY"
        else "Preview the deployment with terraform plan only. Do NOT run terraform apply."
    )

    prompt = f"""
    Deploy the {deps.intent.project_type.value} application to {deps.intent.cloud_provider.value}.

    Mode: {deps.mode}
    {mode_instruction}

    Deployment configuration:
    - Region: {deps.intent.region}
    - Tier: {deps.intent.scaling_tier.value}
    - Resources: {deps.intent.resources.cpu}, {deps.intent.resources.memory}

    Steps:
    1. Run terraform_plan to preview changes
    2. If mode is APPLY and plan looks good, run terraform_apply
    3. After apply, get deployment outputs to find live URLs
    4. If any errors occur, use diagnose_error to understand and report them
    """

    result = await agent.run(prompt, deps=deps)
    return result.output
