"""
Infrastructure State Pydantic models.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ResourceState(BaseModel):
    """Individual resource state."""

    resource_id: str = Field(..., description="Provider resource identifier")
    resource_type: str = Field(..., description="Resource type (e.g., app_platform, pages)")
    name: str = Field(..., description="Resource name")
    status: str = Field(..., description="Current status")
    url: str | None = Field(default=None, description="Resource URL if applicable")
    region: str | None = Field(default=None, description="Deployment region")
    metadata: dict = Field(default_factory=dict, description="Additional resource metadata")


class InfrastructureState(BaseModel):
    """Infrastructure state for a deployment."""

    id: UUID = Field(..., description="Unique state identifier")
    deployment_id: UUID = Field(..., description="Associated deployment ID")
    provider: str = Field(..., description="Cloud provider")
    resources: list[ResourceState] = Field(default_factory=list, description="Resource states")
    is_healthy: bool = Field(default=True, description="Overall health status")
    drift_detected: bool = Field(default=False, description="Whether configuration drift was detected")
    last_synced_at: datetime = Field(..., description="Last sync timestamp")

    model_config = {"from_attributes": True}


class ProviderSummary(BaseModel):
    """Summary of resources by provider."""

    provider: str = Field(..., description="Cloud provider name")
    resource_count: int = Field(default=0, description="Total resources")
    healthy_count: int = Field(default=0, description="Healthy resources")
    deployment_count: int = Field(default=0, description="Number of deployments")


class InfrastructureDashboard(BaseModel):
    """Unified infrastructure dashboard data."""

    providers: list[ProviderSummary] = Field(default_factory=list)
    total_deployments: int = Field(default=0, description="Total active deployments")
    total_resources: int = Field(default=0, description="Total managed resources")
    healthy_resources: int = Field(default=0, description="Total healthy resources")
    drift_count: int = Field(default=0, description="Deployments with drift detected")
    last_synced_at: datetime | None = Field(default=None, description="Last global sync")


class InfrastructureExportRequest(BaseModel):
    """Request for infrastructure state export."""

    format: str = Field(default="json", pattern="^(json|terraform)$", description="Export format")
    deployment_ids: list[UUID] | None = Field(default=None, description="Specific deployments to export")


class InfrastructureExportResponse(BaseModel):
    """Response with export download URL."""

    export_url: str = Field(..., description="Signed URL for download (expires in 1 hour)")
    metadata: dict = Field(
        default_factory=dict,
        description="Export metadata (exported_at, deployment_count, total_size_bytes)",
    )


class DriftReport(BaseModel):
    """Configuration drift report for a deployment."""

    deployment_id: UUID = Field(..., description="Deployment with drift")
    detected_at: datetime = Field(..., description="When drift was detected")
    expected_state: dict = Field(..., description="Expected configuration")
    actual_state: dict = Field(..., description="Actual configuration from provider")
    differences: list[str] = Field(default_factory=list, description="List of differences")
