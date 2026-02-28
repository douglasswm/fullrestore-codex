"""MCP tool definitions for FullRestore.

Exposes FullRestore functionality as MCP tools for Claude Code CLI integration.
"""

import logging
from collections.abc import Callable, Coroutine
from typing import Any

logger = logging.getLogger(__name__)

# Type alias for tool handlers
ToolHandler = Callable[..., Coroutine[Any, Any, dict[str, Any]]]


# Tool schemas for MCP
MCP_TOOLS = [
    {
        "name": "analyze_repository",
        "description": (
            "Analyze a GitHub repository to understand its structure, dependencies, and deployment requirements."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repository_url": {
                    "type": "string",
                    "description": "GitHub repository URL (e.g., 'owner/repo')",
                },
                "branch": {
                    "type": "string",
                    "description": "Branch to analyze (default: main)",
                    "default": "main",
                },
            },
            "required": ["repository_url"],
        },
    },
    {
        "name": "generate_deployment_plan",
        "description": (
            "Generate a deployment plan for deploying repositories. "
            "Analyzes the codebase and creates a deployment plan with resources and costs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repository_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "UUIDs of repositories to deploy",
                },
                "user_preferences": {
                    "type": "string",
                    "description": "Natural language infrastructure preferences (e.g., 'use smallest instances')",
                },
                "max_monthly_cost": {
                    "type": "number",
                    "description": "Maximum monthly cost limit in USD",
                    "default": 100,
                },
            },
            "required": ["repository_ids"],
        },
    },
    {
        "name": "get_deployment_status",
        "description": "Check the status of a deployment by its ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deployment_id": {
                    "type": "string",
                    "description": "UUID of the deployment to check",
                },
            },
            "required": ["deployment_id"],
        },
    },
    {
        "name": "terraform_plan",
        "description": (
            "Run terraform plan for a deployment. Shows what resources will be created without applying changes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "deployment_id": {
                    "type": "string",
                    "description": "UUID of the deployment",
                },
            },
            "required": ["deployment_id"],
        },
    },
    {
        "name": "terraform_apply",
        "description": (
            "Apply terraform changes for a deployment. "
            "CAUTION: This will create actual cloud resources and incur costs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "deployment_id": {
                    "type": "string",
                    "description": "UUID of the deployment",
                },
                "confirm": {
                    "type": "boolean",
                    "description": "Must be true to confirm apply. This creates real resources.",
                    "default": False,
                },
            },
            "required": ["deployment_id", "confirm"],
        },
    },
    {
        "name": "list_repositories",
        "description": "List connected GitHub repositories for the current user.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page": {
                    "type": "integer",
                    "description": "Page number for pagination",
                    "default": 1,
                },
                "per_page": {
                    "type": "integer",
                    "description": "Results per page",
                    "default": 20,
                },
            },
        },
    },
    {
        "name": "list_deployments",
        "description": "List deployments for the current user.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "description": "Filter by status (live, failed, pending)",
                    "enum": ["live", "failed", "pending", "all"],
                },
                "page": {
                    "type": "integer",
                    "description": "Page number",
                    "default": 1,
                },
            },
        },
    },
    {
        "name": "get_resource_pricing",
        "description": (
            "Get pricing information for DigitalOcean resources. "
            "Useful for estimating costs before creating deployment plans."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "resource_type": {
                    "type": "string",
                    "description": "Type of resource",
                    "enum": ["droplet", "database", "load_balancer", "kubernetes"],
                },
                "size": {
                    "type": "string",
                    "description": "Size slug (e.g., 's-1vcpu-1gb'). Omit to list available sizes.",
                },
            },
            "required": ["resource_type"],
        },
    },
]


async def handle_analyze_repository(
    repository_url: str,
    branch: str = "main",
) -> dict[str, Any]:
    """Handle analyze_repository tool call."""
    logger.info(f"MCP: Analyzing repository {repository_url}@{branch}")

    # In production, this would call the analysis service
    return {
        "status": "success",
        "repository": repository_url,
        "branch": branch,
        "message": "Repository analysis would be performed here",
        "analysis": {
            "project_type": "detected_type",
            "has_docker": False,
            "has_typescript": False,
        },
    }


async def handle_generate_deployment_plan(
    repository_ids: list[str],
    user_preferences: str | None = None,
    max_monthly_cost: float = 100,
) -> dict[str, Any]:
    """Handle generate_deployment_plan tool call."""
    logger.info(f"MCP: Generating deployment plan for {len(repository_ids)} repositories")

    return {
        "status": "success",
        "deployment_id": "proposal-uuid-here",
        "repository_count": len(repository_ids),
        "user_preferences": user_preferences,
        "max_cost": max_monthly_cost,
        "message": "Proposal generation would be triggered here",
    }


async def handle_get_deployment_status(
    deployment_id: str,
) -> dict[str, Any]:
    """Handle get_deployment_status tool call."""
    logger.info(f"MCP: Getting deployment status for {deployment_id}")

    return {
        "status": "success",
        "deployment_id": deployment_id,
        "deployment_status": "live",
        "message": "Deployment status would be fetched here",
    }


async def handle_terraform_plan(
    deployment_id: str,
) -> dict[str, Any]:
    """Handle terraform_plan tool call."""
    from src.services.tools.execution import terraform_plan

    logger.info(f"MCP: Running terraform plan for deployment {deployment_id}")

    result = await terraform_plan(deployment_id)
    return result


async def handle_terraform_apply(
    deployment_id: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """Handle terraform_apply tool call."""
    logger.info(f"MCP: Terraform apply for deployment {deployment_id}, confirm={confirm}")

    if not confirm:
        return {
            "status": "error",
            "error": "You must set confirm=true to apply changes. This will create real cloud resources.",
        }

    from src.services.tools.execution import terraform_apply

    result = await terraform_apply(deployment_id, plan_approved=True)
    return result


async def handle_list_repositories(
    page: int = 1,
    per_page: int = 20,
) -> dict[str, Any]:
    """Handle list_repositories tool call."""
    logger.info(f"MCP: Listing repositories page={page}")

    return {
        "status": "success",
        "repositories": [],
        "total": 0,
        "page": page,
        "per_page": per_page,
        "message": "Repository listing would be performed here",
    }


async def handle_list_deployments(
    status: str = "all",
    page: int = 1,
) -> dict[str, Any]:
    """Handle list_deployments tool call."""
    logger.info(f"MCP: Listing deployments status={status}")

    return {
        "status": "success",
        "deployments": [],
        "total": 0,
        "filter_status": status,
        "page": page,
        "message": "Deployment listing would be performed here",
    }


async def handle_get_resource_pricing(
    resource_type: str,
    size: str | None = None,
) -> dict[str, Any]:
    """Handle get_resource_pricing tool call."""
    from src.services.tools.cognitive import get_resource_pricing

    logger.info(f"MCP: Getting pricing for {resource_type} size={size}")

    result = await get_resource_pricing(resource_type, size)
    return result


# Tool handler mapping
TOOL_HANDLERS: dict[str, ToolHandler] = {
    "analyze_repository": handle_analyze_repository,
    "generate_deployment_plan": handle_generate_deployment_plan,
    "get_deployment_status": handle_get_deployment_status,
    "terraform_plan": handle_terraform_plan,
    "terraform_apply": handle_terraform_apply,
    "list_repositories": handle_list_repositories,
    "list_deployments": handle_list_deployments,
    "get_resource_pricing": handle_get_resource_pricing,
}
