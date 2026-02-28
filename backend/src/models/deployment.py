"""
Deployment Pydantic models.
"""

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field


class DeploymentStatus(str, Enum):
    """Deployment status enumeration."""

    PENDING = "pending"
    PENDING_REVIEW = "pending_review"  # Awaiting PR approval in GitOps flow
    ANALYZING = "analyzing"
    PROVISIONING = "provisioning"
    DEPLOYING = "deploying"
    LIVE = "live"
    FAILED = "failed"
    DESTROYING = "destroying"
    DESTROYED = "destroyed"
    ROLLING_BACK = "rolling_back"
    UNKNOWN = "unknown"


class DeploymentBase(BaseModel):
    """Base deployment model."""

    repository_id: UUID = Field(..., description="Repository being deployed")
    provider: str = Field(..., description="Cloud provider (digitalocean, cloudflare)")


class DeploymentCreate(DeploymentBase):
    """Model for creating a new deployment."""

    repository_url: str | None = Field(default=None, description="Repository URL (owner/repo format)")
    intent_id: UUID | None = Field(default=None, description="Pre-generated intent ID")
    environment_variables: dict[str, str] | None = Field(default=None, description="Environment variable values")
    region: str | None = Field(default=None, description="Optional region override")
    tier: str | None = Field(default=None, description="Optional scaling tier override")


class DeploymentUpdate(BaseModel):
    """Model for updating deployment fields."""

    status: DeploymentStatus | None = None
    live_url: str | None = None
    error_message: str | None = None
    terraform_state_key: str | None = None
    commit_sha: str | None = None


class PullRequestStatus(str, Enum):
    """Pull request status for GitOps deployments."""

    OPEN = "open"
    MERGED = "merged"
    CLOSED = "closed"


class PlanStatus(str, Enum):
    """Terraform plan status."""

    SUCCESS = "success"
    FAILURE = "failure"


class SecurityScanStatus(str, Enum):
    """Security scan status values."""

    PASSED = "passed"  # All security checks passed
    WARNING = "warning"  # Non-blocking issues found
    ERROR = "error"  # Blocking security issues
    UNAVAILABLE = "unavailable"  # Scanning tools not available


class Deployment(DeploymentBase):
    """Full deployment model with all fields."""

    id: UUID = Field(..., description="Unique deployment identifier")
    user_id: UUID = Field(..., description="Owner user ID")
    status: DeploymentStatus = Field(default=DeploymentStatus.PENDING)
    deployment_intent: dict = Field(..., description="Full deployment intent JSON")
    terraform_state_key: str | None = Field(default=None, description="S3 key for Terraform state")
    live_url: str | None = Field(default=None, description="Live deployment URL")
    error_message: str | None = Field(default=None, description="Error message if failed")
    version: int = Field(default=1, description="Deployment version number")
    commit_sha: str | None = Field(default=None, description="Git commit SHA")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    deployed_at: datetime | None = Field(default=None, description="Successful deployment timestamp")
    destroyed_at: datetime | None = Field(default=None, description="Teardown timestamp")

    # GitOps fields
    use_gitops: bool = Field(default=False, description="Whether to use GitOps workflow")
    gitops_branch: str | None = Field(default=None, description="GitOps branch name")
    pull_request_number: int | None = Field(default=None, description="GitHub PR number")
    pull_request_url: str | None = Field(default=None, description="GitHub PR URL")
    pull_request_status: PullRequestStatus | None = Field(default=None, description="PR status")
    last_plan_output: str | None = Field(default=None, description="Last Atlantis plan output")
    last_plan_status: PlanStatus | None = Field(default=None, description="Last plan status")
    correction_attempts: int = Field(default=0, description="Number of AI correction attempts")

    # Security scan fields
    security_scan_status: SecurityScanStatus | None = Field(
        default=None, description="Security scan status (passed, warning, error, unavailable)"
    )
    security_issues_count: int | None = Field(default=None, description="Number of security issues found")

    model_config = {"from_attributes": True}


class DeploymentSummary(BaseModel):
    """Summarized deployment information for lists."""

    id: UUID
    repository_id: UUID
    repository_name: str | None = None
    provider: str
    status: DeploymentStatus
    live_url: str | None = None
    created_at: datetime
    deployed_at: datetime | None = None

    model_config = {"from_attributes": True}


class DeploymentList(BaseModel):
    """Paginated list of deployments."""

    deployments: list[DeploymentSummary]
    total: int = Field(..., description="Total number of deployments")
    page: int = Field(default=1, ge=1)
    per_page: int = Field(default=20, ge=1, le=100)


class DeploymentHistory(BaseModel):
    """Historical deployment version."""

    id: UUID
    deployment_id: UUID
    version: int
    deployment_intent: dict
    terraform_state_key: str | None = None
    commit_sha: str | None = None
    created_at: datetime
    expires_at: datetime

    model_config = {"from_attributes": True}


class BatchDeploymentRequest(BaseModel):
    """Request for deploying multiple repositories."""

    deployments: list[DeploymentCreate] = Field(..., min_length=1, max_length=10)


class BatchDeploymentResponse(BaseModel):
    """Response for batch deployment request."""

    deployment_ids: list[UUID]
    failed: list[dict] = Field(default_factory=list, description="Failed deployments with errors")
