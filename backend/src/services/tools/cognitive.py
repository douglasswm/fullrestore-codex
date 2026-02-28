"""Cognitive plane tools for the AI DevOps assistant.

These are read-only, safe tools that can be used in both PLAN and APPLY modes.
They provide information gathering and validation capabilities without making changes.
"""

import logging
from typing import Any

from src.services.pricing.do_pricing import (
    DO_APP_PLATFORM_PRICES,
    DO_DATABASE_PRICES,
    DO_DROPLET_PRICES,
    DO_LOAD_BALANCER_PRICES,
    DatabaseEngine,
    calculate_database_cost,
    calculate_droplet_cost,
    calculate_load_balancer_cost,
)
from src.services.tools.registry import ToolCategory, tool_registry

logger = logging.getLogger(__name__)


# =============================================================================
# Tool Handlers
# =============================================================================


async def get_resource_pricing(
    resource_type: str,
    size: str | None = None,
    region: str = "nyc1",
) -> dict[str, Any]:
    """Get pricing information for a DigitalOcean resource.

    Args:
        resource_type: Type of resource (droplet, database, load_balancer, app_platform)
        size: Size slug for the resource
        region: DigitalOcean region

    Returns:
        Pricing information including monthly cost
    """
    pricing_data: dict[str, Any] = {
        "resource_type": resource_type,
        "size": size,
        "region": region,
    }

    if resource_type == "droplet":
        if size:
            monthly_cost = calculate_droplet_cost(size)
            pricing_data["monthly_cost_usd"] = monthly_cost
            pricing_data["hourly_cost_usd"] = round(monthly_cost / 730, 4)
        else:
            # Return available sizes
            pricing_data["available_sizes"] = list(DO_DROPLET_PRICES.keys())[:20]
            pricing_data["price_range"] = {
                "min": min(DO_DROPLET_PRICES.values()),
                "max": max(DO_DROPLET_PRICES.values()),
            }

    elif resource_type == "database":
        if size:
            # Default to PostgreSQL pricing
            monthly_cost = calculate_database_cost(size, DatabaseEngine.POSTGRES)
            pricing_data["monthly_cost_usd"] = monthly_cost
            pricing_data["note"] = "Price shown for PostgreSQL. Other engines may vary."
        else:
            pricing_data["available_sizes"] = list(DO_DATABASE_PRICES.keys())
            pricing_data["engines"] = [e.value for e in DatabaseEngine]

    elif resource_type == "load_balancer":
        if size:
            monthly_cost = calculate_load_balancer_cost(size)
            pricing_data["monthly_cost_usd"] = monthly_cost
        else:
            pricing_data["available_sizes"] = list(DO_LOAD_BALANCER_PRICES.keys())
            pricing_data["prices"] = DO_LOAD_BALANCER_PRICES

    elif resource_type == "app_platform":
        if size:
            monthly_cost = DO_APP_PLATFORM_PRICES.get(size, 5.0)
            pricing_data["monthly_cost_usd"] = monthly_cost
        else:
            pricing_data["available_sizes"] = list(DO_APP_PLATFORM_PRICES.keys())
            pricing_data["prices"] = DO_APP_PLATFORM_PRICES

    else:
        pricing_data["error"] = f"Unknown resource type: {resource_type}"
        pricing_data["supported_types"] = ["droplet", "database", "load_balancer", "app_platform"]

    return pricing_data


async def validate_resource_spec(
    resource_type: str,
    spec: dict[str, Any],
) -> dict[str, Any]:
    """Validate a resource specification.

    Args:
        resource_type: Type of resource
        spec: Resource specification to validate

    Returns:
        Validation result with errors and warnings
    """
    errors: list[str] = []
    warnings: list[str] = []
    validated_spec = spec.copy()

    if resource_type == "droplet":
        size = spec.get("size")
        if not size:
            errors.append("Droplet size is required")
        elif size not in DO_DROPLET_PRICES:
            errors.append(f"Invalid droplet size: {size}")
            # Suggest similar sizes
            similar = [s for s in DO_DROPLET_PRICES if size.split("-")[0] in s][:3]
            if similar:
                warnings.append(f"Did you mean one of: {', '.join(similar)}?")

        region = spec.get("region")
        if not region:
            warnings.append("No region specified, will use default (nyc1)")
            validated_spec["region"] = "nyc1"

    elif resource_type == "database":
        size = spec.get("size")
        engine = spec.get("engine")

        if not size:
            errors.append("Database size is required")
        elif size not in DO_DATABASE_PRICES:
            errors.append(f"Invalid database size: {size}")

        if not engine:
            warnings.append("No engine specified, defaulting to PostgreSQL")
            validated_spec["engine"] = "pg"
        elif engine not in [e.value for e in DatabaseEngine]:
            errors.append(f"Invalid database engine: {engine}")

        num_nodes = spec.get("num_nodes", 1)
        if num_nodes > 3:
            warnings.append("Maximum 3 nodes supported for HA. Using 3 nodes.")
            validated_spec["num_nodes"] = 3

    elif resource_type == "app_platform":
        instance_size = spec.get("instance_size")
        if instance_size and instance_size not in DO_APP_PLATFORM_PRICES:
            errors.append(f"Invalid App Platform size: {instance_size}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "validated_spec": validated_spec if len(errors) == 0 else None,
    }


async def recommend_resource_size(
    workload_type: str,
    expected_traffic: str,
    has_database: bool = False,
) -> dict[str, Any]:
    """Recommend resource sizes based on workload characteristics.

    Args:
        workload_type: Type of workload (web, api, worker, static)
        expected_traffic: Expected traffic level (low, medium, high, very_high)
        has_database: Whether a database is needed

    Returns:
        Resource recommendations with reasoning
    """
    recommendations: dict[str, Any] = {
        "workload_type": workload_type,
        "expected_traffic": expected_traffic,
        "compute": {},
        "database": None if not has_database else {},
        "estimated_monthly_cost_usd": 0.0,
        "reasoning": [],
    }

    # Compute recommendations based on workload
    if workload_type == "static":
        recommendations["compute"] = {
            "type": "app_platform",
            "size": "basic-xxs" if expected_traffic == "low" else "basic-xs",
        }
        recommendations["reasoning"].append("Static sites work well on App Platform with minimal resources")

    elif workload_type in ("web", "api"):
        size_map = {
            "low": "s-1vcpu-1gb",
            "medium": "s-2vcpu-2gb",
            "high": "s-4vcpu-8gb",
            "very_high": "g-4vcpu-16gb",
        }
        recommendations["compute"] = {
            "type": "droplet",
            "size": size_map.get(expected_traffic, "s-1vcpu-2gb"),
            "count": 2 if expected_traffic in ("high", "very_high") else 1,
        }
        if expected_traffic in ("high", "very_high"):
            recommendations["reasoning"].append(
                "High traffic workloads benefit from multiple instances behind a load balancer"
            )
            recommendations["load_balancer"] = {"size": "lb-small"}

    elif workload_type == "worker":
        size_map = {
            "low": "s-1vcpu-2gb",
            "medium": "s-2vcpu-4gb",
            "high": "c-4",
            "very_high": "c-8",
        }
        recommendations["compute"] = {
            "type": "droplet",
            "size": size_map.get(expected_traffic, "s-2vcpu-4gb"),
        }
        recommendations["reasoning"].append("CPU-optimized instances recommended for worker workloads")

    # Database recommendations
    if has_database:
        db_size_map = {
            "low": "db-s-1vcpu-1gb",
            "medium": "db-s-1vcpu-2gb",
            "high": "db-s-2vcpu-4gb",
            "very_high": "db-s-4vcpu-8gb",
        }
        recommendations["database"] = {
            "size": db_size_map.get(expected_traffic, "db-s-1vcpu-2gb"),
            "engine": "pg",
            "num_nodes": 2 if expected_traffic in ("high", "very_high") else 1,
        }
        if expected_traffic in ("high", "very_high"):
            recommendations["reasoning"].append("High availability (2 nodes) recommended for production databases")

    # Calculate estimated cost
    total_cost = 0.0
    compute = recommendations["compute"]
    if compute.get("type") == "droplet":
        total_cost += calculate_droplet_cost(compute["size"], compute.get("count", 1))
    elif compute.get("type") == "app_platform":
        total_cost += DO_APP_PLATFORM_PRICES.get(compute["size"], 5.0)

    if recommendations.get("load_balancer"):
        total_cost += calculate_load_balancer_cost(recommendations["load_balancer"]["size"])

    if recommendations["database"]:
        total_cost += calculate_database_cost(
            recommendations["database"]["size"],
            recommendations["database"]["engine"],
            recommendations["database"].get("num_nodes", 1),
        )

    recommendations["estimated_monthly_cost_usd"] = round(total_cost, 2)

    return recommendations


async def generate_task_plan(
    user_request: str,
    available_actions: list[str],
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a structured task plan before execution.

    This tool should be called FIRST to outline what steps will be taken.
    The plan helps users understand what will happen before any changes.

    Args:
        user_request: The user's deployment request
        available_actions: List of actions that can be taken
        context: Optional context like repo analysis, existing resources

    Returns:
        Structured plan with steps, estimates, and risks
    """
    # This is a cognitive/planning tool - the AI generates the plan content
    # based on the inputs. The actual plan content comes from Claude's response.
    plan: dict[str, Any] = {
        "request_summary": user_request[:200],
        "steps": [],
        "estimated_duration_minutes": 5,
        "risks": [],
        "requires_user_approval": True,
    }

    # Add context-based insights
    if context:
        if context.get("has_database"):
            plan["risks"].append("Database provisioning may take 3-5 minutes")
        if context.get("has_docker"):
            plan["steps"].append(
                {
                    "id": "build",
                    "action": "Build Docker image",
                    "description": "Build container from Dockerfile",
                    "tool_name": "docker_build",
                    "status": "pending",
                }
            )

    return plan


async def detect_build_config(
    repo_analysis: dict[str, Any],
) -> dict[str, Any]:
    """Detect build configuration from repository analysis.

    Args:
        repo_analysis: Repository analysis result

    Returns:
        Detected build configuration
    """
    project_type = repo_analysis.get("project_type", "unknown")
    has_docker = repo_analysis.get("has_docker", False)
    has_typescript = repo_analysis.get("has_typescript", False)
    _ = repo_analysis.get("framework_version")  # Reserved for future use

    config: dict[str, Any] = {
        "project_type": project_type,
        "detected": True,
        "build_command": None,
        "start_command": None,
        "output_directory": None,
        "deployment_mode": "buildpack",
        "recommendations": [],
    }

    # Detect based on project type
    if project_type == "nextjs":
        config["build_command"] = "npm run build"
        config["output_directory"] = ".next"

        # Check for static export
        if repo_analysis.get("output_directory") == "out":
            config["output_directory"] = "out"
            config["deployment_mode"] = "static"
            config["recommendations"].append(
                "Static export detected. Consider deploying to Spaces CDN for cost savings."
            )
        else:
            config["start_command"] = "npm start"
            config["recommendations"].append("SSR Next.js app detected. Requires Node.js runtime.")

    elif project_type == "react":
        config["build_command"] = "npm run build"
        config["output_directory"] = "build"
        config["deployment_mode"] = "static"
        config["recommendations"].append("React SPA can be deployed as static files to Spaces CDN.")

    elif project_type == "node":
        config["build_command"] = "npm install"
        config["start_command"] = "npm start"
        config["recommendations"].append("Node.js app requires runtime environment.")

    elif project_type == "python":
        config["build_command"] = "pip install -r requirements.txt"
        config["start_command"] = "python app.py"
        config["recommendations"].append("Python app detected. Consider using Gunicorn for production.")

    # Docker override
    if has_docker:
        config["deployment_mode"] = "dockerfile"
        config["recommendations"].append("Dockerfile detected. Will use Docker build for deployment.")

    # TypeScript considerations
    if has_typescript:
        config["recommendations"].append("TypeScript detected. Build step will compile to JavaScript.")

    return config


# =============================================================================
# Register Tools
# =============================================================================


def register_cognitive_tools() -> None:
    """Register all cognitive tools with the global registry."""

    tool_registry.register(
        name="get_resource_pricing",
        description=(
            "Get pricing information for DigitalOcean resources. "
            "Use this to check costs before including resources in a proposal. "
            "Supports droplets, databases, load balancers, and App Platform."
        ),
        category=ToolCategory.COGNITIVE,
        input_schema={
            "type": "object",
            "properties": {
                "resource_type": {
                    "type": "string",
                    "description": "Type of resource: droplet, database, load_balancer, app_platform",
                    "enum": ["droplet", "database", "load_balancer", "app_platform"],
                },
                "size": {
                    "type": "string",
                    "description": "Size slug (e.g., 's-1vcpu-1gb', 'db-s-1vcpu-2gb'). Omit to list available sizes.",
                },
                "region": {
                    "type": "string",
                    "description": "DigitalOcean region (e.g., 'nyc1', 'sfo3')",
                    "default": "nyc1",
                },
            },
            "required": ["resource_type"],
        },
        handler=get_resource_pricing,
    )

    tool_registry.register(
        name="validate_resource_spec",
        description=(
            "Validate a resource specification before deployment. "
            "Checks for valid sizes, required fields, and configuration issues. "
            "Returns errors and warnings to help build correct proposals."
        ),
        category=ToolCategory.COGNITIVE,
        input_schema={
            "type": "object",
            "properties": {
                "resource_type": {
                    "type": "string",
                    "description": "Type of resource to validate",
                    "enum": ["droplet", "database", "load_balancer", "app_platform", "kubernetes"],
                },
                "spec": {
                    "type": "object",
                    "description": "Resource specification to validate",
                    "additionalProperties": True,
                },
            },
            "required": ["resource_type", "spec"],
        },
        handler=validate_resource_spec,
    )

    tool_registry.register(
        name="recommend_resource_size",
        description=(
            "Get resource size recommendations based on workload type and expected traffic. "
            "Provides compute, database, and load balancer suggestions with cost estimates. "
            "Use this to help users choose appropriate infrastructure sizing."
        ),
        category=ToolCategory.COGNITIVE,
        input_schema={
            "type": "object",
            "properties": {
                "workload_type": {
                    "type": "string",
                    "description": "Type of workload",
                    "enum": ["web", "api", "worker", "static"],
                },
                "expected_traffic": {
                    "type": "string",
                    "description": "Expected traffic level",
                    "enum": ["low", "medium", "high", "very_high"],
                },
                "has_database": {
                    "type": "boolean",
                    "description": "Whether the application needs a database",
                    "default": False,
                },
            },
            "required": ["workload_type", "expected_traffic"],
        },
        handler=recommend_resource_size,
    )

    tool_registry.register(
        name="detect_build_config",
        description=(
            "Detect build configuration from repository analysis results. "
            "Determines build commands, output directories, and deployment mode "
            "based on detected project type and frameworks."
        ),
        category=ToolCategory.COGNITIVE,
        input_schema={
            "type": "object",
            "properties": {
                "repo_analysis": {
                    "type": "object",
                    "description": "Repository analysis result containing project_type, has_docker, etc.",
                    "properties": {
                        "project_type": {"type": "string"},
                        "has_docker": {"type": "boolean"},
                        "has_typescript": {"type": "boolean"},
                        "framework_version": {"type": "string"},
                        "output_directory": {"type": "string"},
                    },
                },
            },
            "required": ["repo_analysis"],
        },
        handler=detect_build_config,
    )

    tool_registry.register(
        name="generate_task_plan",
        description=(
            "Generate a structured task plan BEFORE executing any actions. "
            "ALWAYS call this tool first when handling a user request to outline "
            "what steps will be taken. The plan helps users understand and approve "
            "the approach before any changes are made."
        ),
        category=ToolCategory.COGNITIVE,
        input_schema={
            "type": "object",
            "properties": {
                "user_request": {
                    "type": "string",
                    "description": "The user's original request or goal",
                },
                "available_actions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of actions/tools that can be used",
                },
                "context": {
                    "type": "object",
                    "description": "Optional context like repo analysis, existing resources",
                    "additionalProperties": True,
                },
            },
            "required": ["user_request", "available_actions"],
        },
        handler=generate_task_plan,
    )


# Auto-register on import
register_cognitive_tools()
