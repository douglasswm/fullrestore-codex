"""Tools available to the Terraform Generation Agent.

These tools allow the agent to query provider schemas, check security
policies, lookup deployment history, and estimate costs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic_ai import RunContext  # noqa: TC002 - needed at runtime for tool registration

if TYPE_CHECKING:
    from src.services.context_lake import ContextLakeResult


class TerraformToolError(Exception):
    """Error from a Terraform tool."""


async def query_resource_schema(
    ctx: RunContext[Any],
    resource_type: str,
) -> dict[str, Any]:
    """Look up exact resource attributes from provider schema.

    Use this to verify that a resource type exists and to understand
    what attributes are required, optional, and computed.

    Args:
        ctx: Run context with dependencies
        resource_type: Full resource type (e.g., "digitalocean_droplet")

    Returns:
        Resource schema with attributes and blocks
    """
    context: ContextLakeResult = ctx.deps.context

    # Check if resource exists in provider schema
    if resource_type not in context.available_resources:
        similar = [r for r in context.available_resources if resource_type.split("_")[0] in r][:5]
        return {
            "error": f"Resource type '{resource_type}' not found in provider schema",
            "similar_resources": similar,
        }

    # Get schema from context
    provider_schema = context.provider_schema
    resources = provider_schema.get("resources", {})

    resource_schema = resources.get(resource_type, {})
    if isinstance(resource_schema, dict):
        return resource_schema

    # If it's a Pydantic model, convert to dict
    if hasattr(resource_schema, "model_dump"):
        return resource_schema.model_dump()

    return {"type": resource_type, "attributes": {}}


async def check_security_policy(
    ctx: RunContext[Any],
    resource_type: str,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify resource configuration against organization security policies.

    Use this to check if a resource type is allowed and if the configuration
    meets security requirements.

    Args:
        ctx: Run context with dependencies
        resource_type: Resource type to check
        config: Optional resource configuration to validate

    Returns:
        Policy check result with any violations
    """
    context: ContextLakeResult = ctx.deps.context

    result: dict[str, Any] = {
        "resource_type": resource_type,
        "allowed": True,
        "violations": [],
        "warnings": [],
    }

    # Check if resource is blocked
    if resource_type in context.blocked_resources:
        result["allowed"] = False
        result["violations"].append(f"Resource type '{resource_type}' is blocked by security policy")

    # Check required tags if config provided
    if config and context.required_tags:
        config_tags = config.get("tags", {})
        for required_key, required_value in context.required_tags.items():
            if required_key not in config_tags:
                result["violations"].append(f"Missing required tag: {required_key}={required_value}")
            elif config_tags[required_key] != required_value:
                result["warnings"].append(
                    f"Tag '{required_key}' should be '{required_value}', got '{config_tags[required_key]}'"
                )

    # Check against Checkov skip rules
    for policy in context.security_policies:
        if policy.policy_type == "checkov_skip":
            checks = policy.policy_json.get("checks", [])
            if checks:
                result["checkov_skips"] = checks

    result["required_tags"] = context.required_tags

    return result


async def lookup_deployment_history(
    ctx: RunContext[Any],
    project_type: str | None = None,
) -> list[dict[str, Any]]:
    """Find similar successful deployment patterns from history.

    Use this to learn from past successful deployments and avoid
    repeating past failures.

    Args:
        ctx: Run context with dependencies
        project_type: Optional filter by project type (e.g., "nextjs")

    Returns:
        List of successful deployment configurations
    """
    context: ContextLakeResult = ctx.deps.context

    # Filter to successful deployments
    patterns = context.successful_patterns

    # If no history, return empty
    if not patterns:
        return []

    # Filter by project type if specified
    if project_type:
        history = [h for h in context.deployment_history if h.project_type == project_type]
        patterns = [h.terraform_config for h in history if h.success][:5]

    return patterns


async def estimate_resource_cost(
    ctx: RunContext[Any],
    resource_type: str,
    config: dict[str, Any],
) -> dict[str, float | str]:
    """Calculate estimated monthly cost for a resource.

    Use this to provide accurate cost estimates to users.

    Args:
        ctx: Run context with dependencies
        resource_type: Resource type (e.g., "digitalocean_droplet")
        config: Resource configuration

    Returns:
        Cost estimate with breakdown
    """
    context: ContextLakeResult = ctx.deps.context

    # Basic cost estimation based on resource type and config
    # In a real implementation, this would query provider pricing APIs
    costs: dict[str, float | str] = {
        "resource_type": resource_type,
        "monthly_cost_usd": 0.0,
        "pricing_tier": "estimated",
    }

    provider = context.provider

    if provider == "digitalocean":
        costs.update(_estimate_digitalocean_cost(resource_type, config))
    elif provider == "aws":
        costs.update(_estimate_aws_cost(resource_type, config))
    elif provider == "cloudflare":
        costs.update(_estimate_cloudflare_cost(resource_type, config))

    return costs


def _estimate_digitalocean_cost(
    resource_type: str,
    config: dict[str, Any],
) -> dict[str, float]:
    """Estimate DigitalOcean resource costs."""
    costs: dict[str, float] = {}

    if resource_type == "digitalocean_droplet":
        size = config.get("size", "s-1vcpu-1gb")
        # Basic size to cost mapping
        size_costs = {
            "s-1vcpu-512mb": 4.0,
            "s-1vcpu-1gb": 6.0,
            "s-1vcpu-2gb": 12.0,
            "s-2vcpu-2gb": 18.0,
            "s-2vcpu-4gb": 24.0,
            "s-4vcpu-8gb": 48.0,
        }
        costs["monthly_cost_usd"] = size_costs.get(size, 6.0)

    elif resource_type == "digitalocean_app":
        # App Platform pricing
        service_config = _extract_digitalocean_app_service_config(config)

        instance_count_raw = service_config.get("instance_count", 1)
        if isinstance(instance_count_raw, int):
            instance_count = max(instance_count_raw, 1)
        elif isinstance(instance_count_raw, str) and instance_count_raw.isdigit():
            instance_count = max(int(instance_count_raw), 1)
        else:
            instance_count = 1

        instance_size_raw = service_config.get("instance_size_slug")
        instance_size = instance_size_raw if isinstance(instance_size_raw, str) and instance_size_raw else "basic-xxs"

        instance_costs = {
            "basic-xxs": 5.0,
            "basic-xs": 10.0,
            "basic-s": 20.0,
            "basic-m": 40.0,
            "professional-xs": 12.0,
            "professional-s": 25.0,
            "professional-m": 50.0,
        }
        costs["monthly_cost_usd"] = instance_costs.get(instance_size, 5.0) * instance_count

    elif resource_type == "digitalocean_database_cluster":
        size = config.get("size", "db-s-1vcpu-1gb")
        node_count = config.get("node_count", 1)
        db_costs = {
            "db-s-1vcpu-1gb": 15.0,
            "db-s-1vcpu-2gb": 30.0,
            "db-s-2vcpu-4gb": 60.0,
        }
        costs["monthly_cost_usd"] = db_costs.get(size, 15.0) * node_count

    elif resource_type == "digitalocean_spaces_bucket":
        costs["monthly_cost_usd"] = 5.0  # Base price for 250GB

    elif resource_type == "digitalocean_loadbalancer":
        costs["monthly_cost_usd"] = 12.0

    return costs


def _extract_digitalocean_app_service_config(config: dict[str, Any]) -> dict[str, Any]:
    """Normalize `digitalocean_app.spec.service` to a single service dict.

    The service block may be represented as either:
    - a dict: {"service": {...}}
    - a list: {"service": [{...}]}
    """
    spec = config.get("spec", {})
    if not isinstance(spec, dict):
        return {}

    service = spec.get("service")
    if isinstance(service, dict):
        return service
    if isinstance(service, list) and service and isinstance(service[0], dict):
        return service[0]
    return {}


def _estimate_aws_cost(
    resource_type: str,
    config: dict[str, Any],
) -> dict[str, float]:
    """Estimate AWS resource costs (simplified)."""
    costs: dict[str, float] = {}

    if resource_type == "aws_instance":
        instance_type = config.get("instance_type", "t3.micro")
        # Simplified pricing (actual varies by region)
        type_costs = {
            "t3.micro": 7.59,
            "t3.small": 15.18,
            "t3.medium": 30.37,
            "t3.large": 60.74,
        }
        costs["monthly_cost_usd"] = type_costs.get(instance_type, 7.59)

    elif resource_type == "aws_db_instance":
        instance_class = config.get("instance_class", "db.t3.micro")
        db_costs = {
            "db.t3.micro": 12.41,
            "db.t3.small": 24.82,
            "db.t3.medium": 49.64,
        }
        costs["monthly_cost_usd"] = db_costs.get(instance_class, 12.41)

    elif resource_type == "aws_s3_bucket":
        costs["monthly_cost_usd"] = 0.023 * 100  # $0.023/GB for first 50TB

    elif resource_type == "aws_lb":
        costs["monthly_cost_usd"] = 16.20 + 0.008 * 100  # Base + LCU

    return costs


def _estimate_cloudflare_cost(
    resource_type: str,
    config: dict[str, Any],
) -> dict[str, float]:
    """Estimate Cloudflare resource costs."""
    costs: dict[str, float] = {}

    # Most Cloudflare resources are free or usage-based
    if resource_type == "cloudflare_pages_project":
        costs["monthly_cost_usd"] = 0.0  # Free tier

    elif resource_type == "cloudflare_worker_script":
        costs["monthly_cost_usd"] = 0.0  # Free tier (10M requests/month)

    elif resource_type == "cloudflare_r2_bucket":
        costs["monthly_cost_usd"] = 0.015 * 10  # $0.015/GB/month

    return costs


async def list_available_resources(
    ctx: RunContext[Any],
    filter_prefix: str | None = None,
) -> list[str]:
    """Discover available resource types for the provider.

    Use this to find what resources are available before using them.

    Args:
        ctx: Run context with dependencies
        filter_prefix: Optional prefix filter (e.g., "digitalocean_database")

    Returns:
        List of matching resource type names
    """
    context: ContextLakeResult = ctx.deps.context

    resources = context.available_resources

    if filter_prefix:
        resources = [r for r in resources if r.startswith(filter_prefix)]

    return resources[:50]  # Limit to 50 results
