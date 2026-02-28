"""Analyze deployment errors and provide recovery suggestions.

Inspired by Pulumi Neo's intelligent error recovery pattern (Neo 3.7).
"""

from dataclasses import dataclass


@dataclass
class ErrorRecovery:
    """Recovery information for a deployment error."""

    error_type: str
    message: str
    suggestions: list[str]
    actions: list[dict]  # {"label": "...", "action": "..."}


# Error patterns and their recovery suggestions
ERROR_PATTERNS = {
    "401": ErrorRecovery(
        error_type="authentication",
        message="Your API credentials are missing or invalid.",
        suggestions=[
            "Go to Settings → Providers to add credentials",
            "Ensure your API token has the required permissions",
        ],
        actions=[
            {"label": "Update Credentials", "action": "open_settings"},
            {"label": "Retry", "action": "retry_deployment"},
        ],
    ),
    "403": ErrorRecovery(
        error_type="authorization",
        message="Insufficient permissions for this operation.",
        suggestions=[
            "Check that your credentials have write access",
            "Verify the token scope includes the required resources",
        ],
        actions=[
            {"label": "Update Credentials", "action": "open_settings"},
        ],
    ),
    "github_403": ErrorRecovery(
        error_type="authorization",
        message="GitHub denied repository write access for this deployment.",
        suggestions=[
            "Ensure the GitHub App has 'Contents: Read and write' permission",
            "Ensure the GitHub App has 'Pull requests: Read and write' permission",
            "Reinstall or refresh the GitHub App on the target repository",
        ],
        actions=[
            {"label": "Retry", "action": "retry_deployment"},
        ],
    ),
    "quota": ErrorRecovery(
        error_type="quota_exceeded",
        message="You've reached your resource quota limit.",
        suggestions=[
            "Delete unused resources to free up quota",
            "Contact your cloud provider to increase limits",
        ],
        actions=[
            {"label": "View Resources", "action": "open_infrastructure"},
        ],
    ),
    "rate_limit": ErrorRecovery(
        error_type="rate_limited",
        message="Too many requests to the cloud provider API.",
        suggestions=[
            "Wait a few minutes before trying again",
            "Consider spacing out your deployments",
        ],
        actions=[
            {"label": "Retry in 1 minute", "action": "retry_delayed"},
        ],
    ),
    "connection": ErrorRecovery(
        error_type="connection_error",
        message="Unable to connect to the cloud provider.",
        suggestions=[
            "Check your internet connection",
            "Verify the cloud provider is not experiencing an outage",
        ],
        actions=[
            {"label": "Check Status", "action": "check_provider_status"},
            {"label": "Retry", "action": "retry_deployment"},
        ],
    ),
    "region": ErrorRecovery(
        error_type="region_unavailable",
        message="The selected region is not available or the resource type isn't supported there.",
        suggestions=[
            "Try a different region",
            "Check if the resource type is available in your chosen region",
        ],
        actions=[
            {"label": "Change Region", "action": "modify_plan"},
        ],
    ),
    "already_exists": ErrorRecovery(
        error_type="resource_conflict",
        message="A resource with this name already exists.",
        suggestions=[
            "Use a different name for your resource",
            "Delete the existing resource if it's no longer needed",
        ],
        actions=[
            {"label": "Modify Plan", "action": "modify_plan"},
            {"label": "View Resources", "action": "open_infrastructure"},
        ],
    ),
}


def analyze_error(error_message: str) -> ErrorRecovery | None:
    """Analyze an error message and return recovery suggestions.

    Args:
        error_message: The error message to analyze

    Returns:
        ErrorRecovery with suggestions, or None if no match
    """
    error_lower = error_message.lower()

    # Check for authentication errors
    if "401" in error_message or "unauthorized" in error_lower:
        return ERROR_PATTERNS["401"]

    # Check for authorization errors
    if ("github" in error_lower or "/repos/" in error_lower) and ("403" in error_message or "forbidden" in error_lower):
        return ERROR_PATTERNS["github_403"]

    if "403" in error_message or "forbidden" in error_lower:
        return ERROR_PATTERNS["403"]

    # Check for quota errors
    if "quota" in error_lower or "limit exceeded" in error_lower or "resource limit" in error_lower:
        return ERROR_PATTERNS["quota"]

    # Check for rate limiting
    if "rate limit" in error_lower or "too many requests" in error_lower or "429" in error_message:
        return ERROR_PATTERNS["rate_limit"]

    # Check for connection errors
    if (
        "connection" in error_lower
        or "timeout" in error_lower
        or "unreachable" in error_lower
        or "could not connect" in error_lower
    ):
        return ERROR_PATTERNS["connection"]

    # Check for region errors
    if "region" in error_lower and ("unavailable" in error_lower or "not supported" in error_lower):
        return ERROR_PATTERNS["region"]

    # Check for resource conflicts
    if "already exists" in error_lower or "duplicate" in error_lower or "conflict" in error_lower:
        return ERROR_PATTERNS["already_exists"]

    # No specific pattern matched
    return None
