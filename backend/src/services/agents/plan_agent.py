"""Plan Agent for Neo two-phase deployment flow.

Phase 1 agent: analyzes user request and generates a DeploymentPlan
with assumptions, risks, and cost estimates BEFORE Terraform generation.

Uses the same Context Lake grounding and tools as TerraformAgent.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from pydantic_ai import Agent

from src.models.deployment_plan import DeploymentPlan
from src.services.agents.base import AgentConfig
from src.services.agents.terraform_agent import TerraformAgentDeps  # noqa: TC001 - needed at runtime for agent deps
from src.services.agents.terraform_tools import (
    check_security_policy,
    estimate_resource_cost,
    list_available_resources,
    lookup_deployment_history,
    query_resource_schema,
)

logger = logging.getLogger(__name__)


PLAN_SYSTEM_PROMPT = """You are a senior DevOps engineer. Analyze the user's deployment request
and provide a deployment plan with assumptions, risks, and cost estimate.

Do NOT generate Terraform code. Your job is to plan what resources are needed,
identify risks, and estimate costs so the user can approve before code generation.

## Context Available

You have access to:
1. **Provider Schema**: Real resource schemas from the OpenTofu Registry
2. **Repository Analysis**: Project type, dependencies, and detected services
3. **Deployment History**: Successful patterns from past deployments
4. **Security Policies**: Organization compliance requirements

## Tools Available

- `query_resource_schema(resource_type)` - Verify resources exist and check attributes
- `check_security_policy(resource_type, config)` - Verify compliance
- `lookup_deployment_history(project_type)` - Find successful patterns
- `estimate_resource_cost(resource_type, config)` - Get cost estimates
- `list_available_resources(prefix)` - Discover available resources

## Planning Guidelines

1. **Identify the right resources** for the project type using `list_available_resources`
2. **Verify each resource exists** with `query_resource_schema`
3. **Check security policies** for any blocked resources
4. **Estimate costs** for each planned resource
5. **Document assumptions** about the project (detected runtime, framework, etc.)
6. **Flag risks** (missing health checks, no SSL, exposed ports, etc.)
7. **Explain your reasoning** for the chosen architecture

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


def _build_plan_prompt(deps: TerraformAgentDeps) -> str:
    """Build the system prompt with injected context."""
    context = deps.context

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
        deps_dict = repo_analysis.get("dependencies", {})
        if deps_dict:
            dep_names = list(deps_dict.keys())[:20]
            repo_lines.append(f"  - dependencies: {', '.join(dep_names)}")
            if len(deps_dict) > 20:
                repo_lines.append(f"    ... and {len(deps_dict) - 20} more")
        repo_analysis_text = "\n".join(repo_lines) if repo_lines else "  (no analysis available)"
    else:
        repo_analysis_text = "  (no analysis available)"

    # Format detected services with rich detail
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

    env_text = ""
    for env in context.environment_variables:
        secret_marker = " [SECRET]" if env.is_secret else ""
        env_text += f"  - {env.name}{secret_marker}\n"
    env_text = env_text or "  (none detected)"

    project_type = "unknown"
    if context.detected_services:
        project_type = context.detected_services[0].get("project_type", "unknown")

    user_req_text = ""
    if deps.user_requirements:
        user_req_text = f"\n## User Requirements\n\n{deps.user_requirements}\n"

    return PLAN_SYSTEM_PROMPT.format(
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


def create_plan_agent(
    model: Any,
    config: AgentConfig | None = None,
) -> Agent[TerraformAgentDeps, DeploymentPlan]:
    """Create the Plan Agent for Phase 1."""
    config = config or AgentConfig()

    # Use a static system prompt; full context with repo analysis is injected in the user message
    agent: Agent[TerraformAgentDeps, DeploymentPlan] = Agent(
        model,
        output_type=DeploymentPlan,
        system_prompt="You are a senior DevOps engineer. Analyze deployment requests and provide plans with assumptions, risks, and cost estimates based on the context provided.",
        retries=config.max_retries,
    )

    agent.tool(query_resource_schema)
    agent.tool(check_security_policy)
    agent.tool(lookup_deployment_history)
    agent.tool(estimate_resource_cost)
    agent.tool(list_available_resources)

    return agent


async def run_plan_agent(
    deps: TerraformAgentDeps,
    model: Any | None = None,
) -> DeploymentPlan:
    """Run the Plan Agent to generate a deployment plan.

    Args:
        deps: Agent dependencies with Context Lake data
        model: Optional LLM model (uses factory if not provided)

    Returns:
        DeploymentPlan with assumptions, risks, and cost estimate
    """
    start_time = time.time()

    if model is None:
        from src.services.agents.factory import get_agent_factory

        factory = get_agent_factory()
        model = factory.model

    agent = create_plan_agent(model)
    prompt = _build_plan_prompt(deps)

    result = await agent.run(
        f"Create a deployment plan for this project.\n\n{prompt}",
        deps=deps,
    )

    elapsed = time.time() - start_time
    logger.info("Plan agent completed in %.1fs", elapsed)

    plan = result.output
    # Preserve original user requirements for Phase 2
    if deps.user_requirements and not plan.user_requirements:
        plan.user_requirements = deps.user_requirements

    return plan
