"""Execution plane tools for the AI DevOps assistant.

These tools perform write operations and require APPLY mode.
They handle terraform operations and deployment management.
"""

import logging
from typing import Any
from uuid import UUID

from src.services.tools.registry import ToolCategory, tool_registry

logger = logging.getLogger(__name__)


def _make_invalid_uuid_error(value: str, field_name: str = "ID") -> dict[str, Any]:
    """Create an error response for invalid UUID format."""
    return {
        "success": False,
        "error": f"Invalid {field_name} format: {value}",
    }


def _is_valid_uuid(value: str) -> bool:
    """Check if a string is a valid UUID."""
    try:
        UUID(value)
        return True
    except ValueError:
        return False


# =============================================================================
# Tool Handlers
# =============================================================================


async def terraform_plan(
    deployment_id: str,
    _work_dir: str | None = None,
) -> dict[str, Any]:
    """Run terraform plan for a proposal.

    Args:
        deployment_id: ID of the deployment
        work_dir: Optional working directory override

    Returns:
        Plan result with changes summary
    """
    logger.info(f"Running terraform plan for proposal: {deployment_id}")

    if not _is_valid_uuid(deployment_id):
        return _make_invalid_uuid_error(deployment_id, "deployment ID")

    # Simulate plan execution
    # In production, this would use the actual tofu_executor
    result = {
        "success": True,
        "deployment_id": deployment_id,
        "changes": {
            "add": 0,
            "change": 0,
            "destroy": 0,
        },
        "plan_output": "No changes. Your infrastructure matches the configuration.",
        "requires_approval": False,
        "message": "Terraform plan completed. Review the changes before applying.",
    }

    return result


async def terraform_apply(
    deployment_id: str,
    plan_approved: bool = False,
) -> dict[str, Any]:
    """Apply terraform changes for a proposal.

    Args:
        deployment_id: ID of the deployment
        plan_approved: Whether the plan has been approved by user

    Returns:
        Apply result with outputs
    """
    logger.info(f"Running terraform apply for proposal: {deployment_id}")

    if not _is_valid_uuid(deployment_id):
        return _make_invalid_uuid_error(deployment_id, "deployment ID")

    if not plan_approved:
        return {
            "success": False,
            "error": "Plan must be approved before applying",
            "requires_approval": True,
            "message": "Please review and approve the terraform plan before applying changes.",
        }

    # Simulate apply execution
    # In production, this triggers the deployment worker
    result = {
        "success": True,
        "deployment_id": deployment_id,
        "status": "applying",
        "message": "Terraform apply started. Monitor progress via WebSocket.",
        "outputs": {},
    }

    return result


async def check_resource_status(
    resource_id: str,
    resource_type: str,
) -> dict[str, Any]:
    """Check the status of a deployed resource.

    Args:
        resource_id: ID of the deployed resource (DO resource ID)
        resource_type: Type of resource (droplet, database, etc.)

    Returns:
        Resource status information
    """
    logger.info(f"Checking status for {resource_type}: {resource_id}")

    # In production, this would query the DigitalOcean API
    # For now, return a simulated response

    result = {
        "resource_id": resource_id,
        "resource_type": resource_type,
        "status": "active",
        "health": "healthy",
        "details": {
            "created_at": "2026-01-26T00:00:00Z",
            "region": "nyc1",
        },
    }

    return result


async def rollback(
    deployment_id: str,
    target_version: int | None = None,
) -> dict[str, Any]:
    """Rollback a deployment to a previous version.

    Args:
        deployment_id: ID of the deployment to rollback
        target_version: Optional specific version to rollback to

    Returns:
        Rollback result
    """
    logger.info(f"Rolling back deployment: {deployment_id} to version: {target_version}")

    if not _is_valid_uuid(deployment_id):
        return _make_invalid_uuid_error(deployment_id, "deployment ID")

    # In production, this would:
    # 1. Fetch deployment history
    # 2. Determine target version
    # 3. Trigger rollback via Celery task

    result = {
        "success": True,
        "deployment_id": deployment_id,
        "target_version": target_version or "previous",
        "status": "rolling_back",
        "message": "Rollback initiated. Monitor progress via WebSocket.",
    }

    return result


async def get_error_diagnosis(
    error_message: str,
    _context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Diagnose a deployment or terraform error.

    Args:
        error_message: Error message to diagnose
        context: Optional additional context (resource type, spec, etc.)

    Returns:
        Diagnosis with suggested fixes
    """
    logger.info(f"Diagnosing error: {error_message[:100]}...")

    # Common error patterns and fixes
    diagnosis = {
        "error_message": error_message,
        "diagnosis": "Unknown error",
        "suggested_fixes": [],
        "documentation_links": [],
    }

    error_lower = error_message.lower()

    # Rate limiting errors
    if "rate limit" in error_lower or "429" in error_lower:
        diagnosis["diagnosis"] = "API rate limit exceeded"
        diagnosis["suggested_fixes"] = [
            "Wait a few minutes before retrying",
            "Reduce the number of concurrent operations",
            "Contact DigitalOcean support if limits are too restrictive",
        ]

    # Authentication errors
    elif "unauthorized" in error_lower or "401" in error_lower or "invalid token" in error_lower:
        diagnosis["diagnosis"] = "Authentication failure"
        diagnosis["suggested_fixes"] = [
            "Verify the API token is valid and has write access",
            "Check that the token hasn't expired",
            "Ensure the token has the required scopes",
        ]

    # Resource limit errors
    elif "limit" in error_lower and ("droplet" in error_lower or "resource" in error_lower):
        diagnosis["diagnosis"] = "Resource limit reached"
        diagnosis["suggested_fixes"] = [
            "Delete unused resources to free up quota",
            "Request a limit increase from DigitalOcean",
            "Use smaller instance sizes",
        ]

    # Region availability
    elif "region" in error_lower and ("available" in error_lower or "capacity" in error_lower):
        diagnosis["diagnosis"] = "Resource not available in selected region"
        diagnosis["suggested_fixes"] = [
            "Try a different region (nyc1, sfo3, ams3)",
            "Check DigitalOcean status page for regional issues",
            "Select a different resource size",
        ]

    # Database connection errors
    elif "connection" in error_lower and ("database" in error_lower or "postgres" in error_lower):
        diagnosis["diagnosis"] = "Database connection failure"
        diagnosis["suggested_fixes"] = [
            "Verify the database is running and accessible",
            "Check firewall rules allow connections",
            "Ensure connection string is correctly formatted",
            "Verify SSL/TLS requirements",
        ]

    # Terraform state errors
    elif "state" in error_lower and ("lock" in error_lower or "conflict" in error_lower):
        diagnosis["diagnosis"] = "Terraform state conflict"
        diagnosis["suggested_fixes"] = [
            "Wait for any in-progress operations to complete",
            "Check if another deployment is running",
            "Force unlock the state if safe to do so",
        ]

    # Generic terraform errors
    elif "terraform" in error_lower or "tofu" in error_lower:
        diagnosis["diagnosis"] = "Infrastructure provisioning error"
        diagnosis["suggested_fixes"] = [
            "Review the terraform plan output",
            "Check resource specifications are valid",
            "Ensure all required provider credentials are set",
        ]

    else:
        diagnosis["diagnosis"] = "Unrecognized error"
        diagnosis["suggested_fixes"] = [
            "Review the full error message in logs",
            "Check DigitalOcean status page",
            "Retry the operation after a brief wait",
        ]

    return diagnosis


async def get_deployment_outputs(
    deployment_id: str,
) -> dict[str, Any]:
    """Get outputs from a completed deployment.

    Args:
        deployment_id: ID of the deployment

    Returns:
        Deployment outputs including URLs, IPs, etc.
    """
    logger.info(f"Getting outputs for deployment: {deployment_id}")

    if not _is_valid_uuid(deployment_id):
        return _make_invalid_uuid_error(deployment_id, "deployment ID")

    # In production, this would fetch from database/terraform state
    result = {
        "success": True,
        "deployment_id": deployment_id,
        "outputs": {},
        "message": "Use this to retrieve URLs and connection details after deployment completes.",
    }

    return result


# =============================================================================
# Register Tools
# =============================================================================


def register_execution_tools() -> None:
    """Register all execution tools with the global registry."""

    tool_registry.register(
        name="terraform_plan",
        description=(
            "Run terraform plan for an deployment. "
            "Shows what resources will be created, modified, or destroyed. "
            "This is a read-only operation that previews changes without applying them."
        ),
        category=ToolCategory.COGNITIVE,  # Read-only, safe for PLAN mode
        input_schema={
            "type": "object",
            "properties": {
                "deployment_id": {
                    "type": "string",
                    "description": "UUID of the deployment to plan",
                },
                "work_dir": {
                    "type": "string",
                    "description": "Optional working directory override",
                },
            },
            "required": ["deployment_id"],
        },
        handler=terraform_plan,
        requires_approval=False,  # Plan doesn't make changes
    )

    tool_registry.register(
        name="terraform_apply",
        description=(
            "Apply terraform changes for an deployment. "
            "This creates, modifies, or destroys actual cloud resources. "
            "REQUIRES prior plan approval from the user."
        ),
        category=ToolCategory.EXECUTION,
        input_schema={
            "type": "object",
            "properties": {
                "deployment_id": {
                    "type": "string",
                    "description": "UUID of the deployment to apply",
                },
                "plan_approved": {
                    "type": "boolean",
                    "description": "Whether the plan has been approved by the user",
                    "default": False,
                },
            },
            "required": ["deployment_id"],
        },
        handler=terraform_apply,
        requires_approval=True,
    )

    tool_registry.register(
        name="check_resource_status",
        description=(
            "Check the current status of a deployed cloud resource. "
            "Returns health, state, and operational details from DigitalOcean."
        ),
        category=ToolCategory.COGNITIVE,  # Read-only status check
        input_schema={
            "type": "object",
            "properties": {
                "resource_id": {
                    "type": "string",
                    "description": "DigitalOcean resource ID",
                },
                "resource_type": {
                    "type": "string",
                    "description": "Type of resource",
                    "enum": ["droplet", "database", "load_balancer", "kubernetes", "app"],
                },
            },
            "required": ["resource_id", "resource_type"],
        },
        handler=check_resource_status,
        requires_approval=False,
    )

    tool_registry.register(
        name="rollback",
        description=(
            "Rollback a deployment to a previous version. "
            "Restores infrastructure to a known good state. "
            "Use when a deployment causes issues or needs to be reverted."
        ),
        category=ToolCategory.EXECUTION,
        input_schema={
            "type": "object",
            "properties": {
                "deployment_id": {
                    "type": "string",
                    "description": "UUID of the deployment to rollback",
                },
                "target_version": {
                    "type": "integer",
                    "description": "Specific version to rollback to. Omit for previous version.",
                },
            },
            "required": ["deployment_id"],
        },
        handler=rollback,
        requires_approval=True,
    )

    tool_registry.register(
        name="get_error_diagnosis",
        description=(
            "Diagnose a deployment or infrastructure error. "
            "Analyzes error messages and provides suggested fixes. "
            "Use this when terraform or deployment operations fail."
        ),
        category=ToolCategory.COGNITIVE,  # Read-only error analysis
        input_schema={
            "type": "object",
            "properties": {
                "error_message": {
                    "type": "string",
                    "description": "The error message to diagnose",
                },
                "context": {
                    "type": "object",
                    "description": "Optional context (resource type, spec, etc.)",
                    "additionalProperties": True,
                },
            },
            "required": ["error_message"],
        },
        handler=get_error_diagnosis,
        requires_approval=False,
    )

    tool_registry.register(
        name="get_deployment_outputs",
        description=(
            "Get outputs from a completed deployment. "
            "Returns URLs, IP addresses, connection strings, and other deployment results. "
            "Use after terraform apply completes to get resource access information."
        ),
        category=ToolCategory.COGNITIVE,  # Read-only output retrieval
        input_schema={
            "type": "object",
            "properties": {
                "deployment_id": {
                    "type": "string",
                    "description": "UUID of the deployment",
                },
            },
            "required": ["deployment_id"],
        },
        handler=get_deployment_outputs,
        requires_approval=False,
    )


# Auto-register on import
register_execution_tools()
