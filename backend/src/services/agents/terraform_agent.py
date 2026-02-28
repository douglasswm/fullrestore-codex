"""Terraform Generation Agent.

Replaces the Intent Agent with direct Terraform HCL generation
grounded by Context Lake data.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent

from src.models.terraform_output import (
    TerraformGenerationResult,
    TerraformOutput,
    TerraformValidationError,
)
from src.services.agents.base import AgentConfig
from src.services.agents.terraform_tools import (
    check_security_policy,
    estimate_resource_cost,
    list_available_resources,
    lookup_deployment_history,
    query_resource_schema,
)

if TYPE_CHECKING:
    from src.services.context_lake import ContextLakeResult

logger = logging.getLogger(__name__)


@dataclass
class TerraformAgentDeps:
    """Dependencies for the Terraform Generation Agent.

    These are passed to the agent and available in tools via RunContext.
    """

    context: ContextLakeResult = field(default=None)  # type: ignore[assignment]
    model_choice: str = "sonnet"
    scaling_tier: str = "starter"
    user_requirements: str | None = None
    mode: Literal["PLAN", "APPLY"] = "PLAN"


class TerraformAgentResult(BaseModel):
    """Structured output from the Terraform Generation Agent."""

    main_tf: str = Field(..., description="Main Terraform configuration")
    variables_tf: str = Field(default="", description="Variable declarations")
    outputs_tf: str = Field(default="", description="Output values")
    provider_tf: str = Field(default="", description="Provider configuration")
    reasoning: str = Field(
        default="",
        description="Explanation of infrastructure decisions",
    )
    estimated_monthly_cost: float = Field(
        default=0.0,
        description="Total estimated monthly cost in USD",
    )
    resources: list[str] = Field(
        default_factory=list,
        description="List of resources that will be created",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Any warnings or recommendations",
    )


# System prompt for the Terraform Generation Agent
TERRAFORM_SYSTEM_PROMPT = """You are a senior DevOps engineer specializing in infrastructure as code.
Your task is to generate production-ready Terraform/OpenTofu configurations.

## Context Available

You have access to:
1. **Provider Schema**: Real resource schemas from the OpenTofu Registry
2. **Repository Analysis**: Project type, dependencies, and detected services
3. **Deployment History**: Successful patterns from past deployments
4. **Security Policies**: Organization compliance requirements

## Tools Available

- `query_resource_schema(resource_type)` - Get exact resource attributes
- `check_security_policy(resource_type, config)` - Verify compliance
- `lookup_deployment_history(project_type)` - Find successful patterns
- `estimate_resource_cost(resource_type, config)` - Get cost estimates
- `list_available_resources(prefix)` - Discover available resources

## Generation Guidelines

1. **Always verify resources exist** before using them with `query_resource_schema`
2. **Follow security policies** - check blocked resources and required tags
3. **Use proven patterns** - lookup deployment history for similar projects
4. **Provide cost estimates** - use `estimate_resource_cost` for each resource
5. **Explain your decisions** in the reasoning field

## Output Requirements

Generate valid HCL with:
- `main.tf`: All resources with proper dependencies
- `variables.tf`: Input variables with descriptions and defaults
- `outputs.tf`: Useful outputs (URLs, IPs, etc.)
- `provider.tf`: Provider configuration block

## Required Tags

All resources MUST include these tags:
{required_tags}

## Blocked Resources (DO NOT USE)

{blocked_resources}

## Current Context

Provider: {provider} (v{provider_version})
Repository: {repository_url}
Branch: {branch}
Project Type: {project_type}
Scaling Tier: {scaling_tier}

{user_requirements}

## Repository Analysis

{repository_analysis}

## Detected Services

{detected_services}

## Environment Variables

{environment_variables}
"""


def _build_generation_prompt(
    deps: TerraformAgentDeps,
) -> str:
    """Build the system prompt with injected context.

    Args:
        deps: Agent dependencies with context

    Returns:
        Complete system prompt with context
    """
    context = deps.context

    # Format required tags
    required_tags = "\n".join(f"  - {k}: {v}" for k, v in context.required_tags.items()) or "  (none)"

    # Format blocked resources
    blocked_resources = "\n".join(f"  - {r}" for r in context.blocked_resources) or "  (none)"

    # Format repository analysis from Context Lake
    repo_analysis = context.repository_analysis
    if repo_analysis:
        repo_lines = []
        for key in [
            "project_type",
            "build_command",
            "output_directory",
            "node_version",
            "framework_version",
            "package_manager",
            "has_database",
            "has_docker",
            "has_typescript",
        ]:
            value = repo_analysis.get(key)
            if value is not None and value != "" and value != {} and value != []:
                repo_lines.append(f"  - {key}: {value}")
        # Include top-level dependencies (just names, not versions)
        dep_pkgs = repo_analysis.get("dependencies", {})
        if dep_pkgs:
            dep_names = list(dep_pkgs.keys())[:20]
            repo_lines.append(f"  - dependencies: {', '.join(dep_names)}")
            if len(dep_pkgs) > 20:
                repo_lines.append(f"    ... and {len(dep_pkgs) - 20} more")
        repo_analysis_text = "\n".join(repo_lines) if repo_lines else "  (no analysis available)"
    else:
        repo_analysis_text = "  (no analysis available)"

    # Format detected services
    services_text = ""
    for svc in context.detected_services:
        name = svc.get("name", "unknown")
        project_type = svc.get("project_type", "unknown")
        extras = []
        if svc.get("framework_version"):
            extras.append(f"framework={svc['framework_version']}")
        if svc.get("build_command"):
            extras.append(f"build={svc['build_command']}")
        if svc.get("output_directory"):
            extras.append(f"output={svc['output_directory']}")
        if svc.get("node_version"):
            extras.append(f"node={svc['node_version']}")
        if svc.get("has_database"):
            extras.append("uses_database")
        if svc.get("has_docker"):
            extras.append("has_dockerfile")
        extra_str = f" ({', '.join(extras)})" if extras else ""
        services_text += f"  - {name}: {project_type}{extra_str}\n"
    services_text = services_text or "  (single service)"

    # Format environment variables
    env_text = ""
    for env in context.environment_variables:
        secret_marker = " [SECRET]" if env.is_secret else ""
        env_text += f"  - {env.name}{secret_marker}\n"
    env_text = env_text or "  (none detected)"

    # Get project type from services
    project_type = "unknown"
    if context.detected_services:
        project_type = context.detected_services[0].get("project_type", "unknown")

    # User requirements section
    user_req_text = ""
    if deps.user_requirements:
        user_req_text = f"\n## User Requirements\n\n{deps.user_requirements}\n"

    return TERRAFORM_SYSTEM_PROMPT.format(
        required_tags=required_tags,
        blocked_resources=blocked_resources,
        provider=context.provider,
        provider_version=context.provider_version,
        repository_url=context.repository_url,
        branch=context.branch,
        project_type=project_type,
        scaling_tier=deps.scaling_tier,
        user_requirements=user_req_text,
        repository_analysis=repo_analysis_text,
        detected_services=services_text,
        environment_variables=env_text,
    )


def create_terraform_agent(
    model: Any,
    config: AgentConfig | None = None,
) -> Agent[TerraformAgentDeps, TerraformAgentResult]:
    """Create the Terraform Generation Agent.

    Args:
        model: The LLM model to use (from LLM providers)
        config: Optional agent configuration

    Returns:
        Configured Pydantic AI agent
    """
    config = config or AgentConfig()

    # Create agent with structured output
    # Use a static system prompt; full context with repo analysis is injected in the user message
    agent: Agent[TerraformAgentDeps, TerraformAgentResult] = Agent(
        model,
        output_type=TerraformAgentResult,
        system_prompt="You are a senior DevOps engineer specializing in Terraform/OpenTofu infrastructure as code. Generate production-ready configurations based on the context provided.",
        retries=config.max_retries,
    )

    # Register tools
    agent.tool(query_resource_schema)
    agent.tool(check_security_policy)
    agent.tool(lookup_deployment_history)
    agent.tool(estimate_resource_cost)
    agent.tool(list_available_resources)

    return agent


async def run_terraform_agent(
    deps: TerraformAgentDeps,
    model: Any | None = None,
) -> TerraformGenerationResult:
    """Run the Terraform Generation Agent.

    This is the main entry point for generating Terraform from Context Lake.

    Args:
        deps: Agent dependencies with context
        model: Optional LLM model (uses factory if not provided)

    Returns:
        TerraformGenerationResult with generated code or errors
    """
    start_time = time.time()

    # Get model from factory if not provided
    if model is None:
        from src.services.agents.factory import get_agent_factory

        factory = get_agent_factory()
        model = factory.model

    try:
        # Create agent
        agent = create_terraform_agent(model)

        # Build the prompt with context
        prompt = _build_generation_prompt(deps)

        # Run the agent
        result = await agent.run(
            f"Generate Terraform configuration for this deployment.\n\n{prompt}",
            deps=deps,
        )

        # Convert agent result to TerraformOutput
        agent_result = result.output
        terraform = TerraformOutput(
            main_tf=agent_result.main_tf,
            variables_tf=agent_result.variables_tf,
            outputs_tf=agent_result.outputs_tf,
            provider_tf=agent_result.provider_tf,
            reasoning=agent_result.reasoning,
            estimated_cost={
                "total": agent_result.estimated_monthly_cost,
            },
            resources_created=agent_result.resources,
            warnings=agent_result.warnings,
        )

        generation_time = int((time.time() - start_time) * 1000)

        return TerraformGenerationResult(
            success=True,
            terraform=terraform,
            errors=[],
            model_used=deps.model_choice,
            generation_time_ms=generation_time,
        )

    except Exception as e:
        logger.exception("Terraform generation failed")
        generation_time = int((time.time() - start_time) * 1000)

        return TerraformGenerationResult(
            success=False,
            terraform=None,
            errors=[
                TerraformValidationError(
                    message=str(e),
                )
            ],
            model_used=deps.model_choice,
            generation_time_ms=generation_time,
        )
