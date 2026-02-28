"""
Pydantic models for plan correction results.
T200 Phase 3 - Self-Correcting AI with Security.

Provides typed models for AI-generated plan corrections following
the Constitutional principle of "Determinism Over AI Guessing".
"""

from enum import Enum
from typing import ClassVar

from pydantic import BaseModel, Field


class ErrorCategory(str, Enum):
    """Categories of Terraform plan errors.

    Some categories are automatically fixable, others require user intervention.
    """

    # Fixable categories
    RESOURCE_CONFIG = "resource_config"  # Invalid resource configuration
    MISSING_ATTRIBUTE = "missing_attribute"  # Required attribute missing
    TYPE_MISMATCH = "type_mismatch"  # Incorrect attribute type
    REGION_MISMATCH = "region_mismatch"  # Region/AZ mismatch
    QUOTA_LIMIT = "quota_limit"  # Quota exceeded, suggest smaller size

    # Unfixable categories - never auto-fix
    PROVIDER_AUTH = "provider_auth"  # Authentication failures
    PERMISSION_DENIED = "permission_denied"  # Insufficient permissions
    EXTERNAL = "external"  # External dependency issues
    NETWORK = "network"  # Network connectivity issues
    UNKNOWN = "unknown"  # Unclassified errors


# Categories that should never be auto-fixed
UNFIXABLE_CATEGORIES = {
    ErrorCategory.PROVIDER_AUTH,
    ErrorCategory.PERMISSION_DENIED,
    ErrorCategory.EXTERNAL,
    ErrorCategory.NETWORK,
}


class PlanCorrectionResult(BaseModel):
    """Result of AI analysis of a Terraform plan failure.

    This model is the output of the Cognitive Plane per Constitutional
    principle: AI outputs Pydantic models only, no direct API calls.
    """

    can_fix: bool = Field(description="Whether the AI can automatically fix this error")

    error_category: ErrorCategory = Field(description="Classification of the error type")

    reason: str = Field(description="Human-readable explanation of why fix is/isn't possible")

    fix_description: str | None = Field(
        default=None,
        description="Brief description of what was fixed (if can_fix=True)",
    )

    fixed_terraform: dict[str, str] | None = Field(
        default=None,
        description="Corrected Terraform files (filename -> content) if can_fix=True",
    )

    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="AI confidence in the fix (0.0-1.0). Only apply fixes >= 0.7",
    )

    requires_user_input: bool = Field(
        default=False,
        description="Whether user input is required to proceed",
    )

    suggested_user_action: str | None = Field(
        default=None,
        description="What the user should do if requires_user_input=True",
    )

    class Config:
        """Pydantic model configuration."""

        json_schema_extra: ClassVar[dict] = {
            "example": {
                "can_fix": True,
                "error_category": "resource_config",
                "reason": "Droplet size 's-1vcpu-512mb' is not valid in nyc1 region",
                "fix_description": "Changed droplet size to 's-1vcpu-1gb'",
                "fixed_terraform": {"main.tf": 'resource "digitalocean_droplet" "app" {\n  size = "s-1vcpu-1gb"\n}'},
                "confidence": 0.85,
                "requires_user_input": False,
                "suggested_user_action": None,
            }
        }


# Minimum confidence threshold for auto-applying fixes
CONFIDENCE_THRESHOLD = 0.7


def is_auto_fixable(result: PlanCorrectionResult) -> bool:
    """Check if a correction result should be automatically applied.

    Args:
        result: The plan correction result

    Returns:
        True if the fix should be automatically applied
    """
    return (
        result.can_fix
        and result.fixed_terraform is not None
        and result.error_category not in UNFIXABLE_CATEGORIES
        and result.confidence >= CONFIDENCE_THRESHOLD
        and not result.requires_user_input
    )
