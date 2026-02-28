"""Utility for sanitizing error messages before returning to clients."""

import re

# Compile patterns for better performance - combined into single pattern
_SENSITIVE_PATTERN = re.compile(
    r"|".join(
        [
            r"token[=:]\s*\S+",
            r"key[=:]\s*\S+",
            r"password[=:]\s*\S+",
            r"secret[=:]\s*\S+",
            r"Bearer\s+\S+",
            r"ghp_[a-zA-Z0-9]+",  # GitHub tokens
            r"gho_[a-zA-Z0-9]+",  # GitHub OAuth tokens
            r"ghu_[a-zA-Z0-9]+",  # GitHub user tokens
            r"ghs_[a-zA-Z0-9]+",  # GitHub server tokens
            r"sk-[a-zA-Z0-9]+",  # API keys (OpenAI, etc.)
            r"dop_v1_[a-zA-Z0-9]+",  # DigitalOcean personal access tokens
        ]
    ),
    re.IGNORECASE,
)

GENERIC_MESSAGES: dict[str, str] = {
    "github_token": "Failed to authenticate with GitHub. Please try again.",
    "analysis": "Failed to analyze repository. Please check the repository URL and try again.",
    "deployment": "Deployment failed. Please check your configuration and try again.",
    "provider": "Failed to connect to provider. Please verify your credentials.",
    "general": "An error occurred. Please try again.",
}

# Maximum message length before we use a generic message
_MAX_MESSAGE_LENGTH = 200


def sanitize_error(error: Exception, context: str = "general") -> str:
    """Sanitize an error message for client consumption.

    Args:
        error: The exception that occurred
        context: Context key for generic message lookup

    Returns:
        Safe error message for client
    """
    message = str(error)
    generic = GENERIC_MESSAGES.get(context, GENERIC_MESSAGES["general"])

    # Check for sensitive patterns or long messages (may contain stack traces)
    if len(message) > _MAX_MESSAGE_LENGTH or _SENSITIVE_PATTERN.search(message):
        return generic

    return message
