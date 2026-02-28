"""
Infrastructure API router.
T131 [US3] - Infrastructure dashboard, state sync, and export endpoints.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from src.api.middleware.auth import AuthenticatedUser, get_current_user
from src.models.infrastructure_state import (
    InfrastructureDashboard,
    InfrastructureExportRequest,
    InfrastructureExportResponse,
)

router = APIRouter(prefix="/infrastructure", tags=["infrastructure"])


# Request/Response Models


class InfrastructureListResponse(BaseModel):
    """Response for infrastructure list endpoint."""

    states: list[dict[str, Any]]
    total: int


class SyncRequest(BaseModel):
    """Request for infrastructure sync."""

    deployment_ids: list[UUID] | None = Field(default=None, description="Specific deployments to sync")
    force: bool = Field(default=False, description="Force sync even if recently synced")


class SyncResponse(BaseModel):
    """Response for sync operation."""

    synced_count: int
    errors: list[dict[str, Any]] = Field(default_factory=list)
    synced_at: datetime


class DriftCheckResponse(BaseModel):
    """Response for drift check."""

    deployment_id: str
    has_drift: bool
    checked_at: datetime
    differences: list[dict[str, Any]]


class ExportListResponse(BaseModel):
    """Response for list exports."""

    exports: list[dict[str, Any]]
    total: int


# Dependencies - services are instantiated in endpoint handlers


# Endpoints


@router.get("", response_model=InfrastructureListResponse)
async def get_infrastructure(
    current_user: AuthenticatedUser = Depends(get_current_user),
    provider: str | None = Query(default=None, description="Filter by provider"),
) -> InfrastructureListResponse:
    """Get all infrastructure states for current user.

    Args:
        current_user: Authenticated user
        provider: Optional provider filter

    Returns:
        List of infrastructure states
    """
    from src.services.state_service import StateService

    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        return InfrastructureListResponse(states=[], total=0)

    user_id = str(user_uuid)
    state_service = StateService(user_id)

    if provider:
        states = await state_service.get_states_by_provider(user_id, provider)
    else:
        states = await state_service.get_user_infrastructure(user_id)

    return InfrastructureListResponse(
        states=[_state_to_dict(s) for s in states],
        total=len(states),
    )


@router.get("/summary", response_model=InfrastructureDashboard)
async def get_infrastructure_summary(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> InfrastructureDashboard:
    """Get infrastructure summary for current user.

    Args:
        current_user: Authenticated user

    Returns:
        Infrastructure dashboard summary
    """
    from src.services.state_service import StateService

    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        # Return empty dashboard for users without DB record
        return InfrastructureDashboard(
            providers=[],
            total_deployments=0,
            total_resources=0,
            healthy_resources=0,
            drift_count=0,
            last_synced_at=None,
        )

    user_id = str(user_uuid)
    state_service = StateService(user_id)

    # Note: summary is fetched but we recalculate from states for now
    # This could be optimized to use the summary directly in future
    _summary = await state_service.get_infrastructure_summary(user_id)
    states = await state_service.get_user_infrastructure(user_id)

    # Calculate provider summaries
    provider_counts: dict[str, dict[str, int]] = {}
    for state in states:
        provider = state.provider
        if provider not in provider_counts:
            provider_counts[provider] = {
                "total": 0,
                "healthy": 0,
                "deployments": set(),
            }
        provider_counts[provider]["total"] += 1
        if getattr(state, "is_healthy", True):
            provider_counts[provider]["healthy"] += 1
        provider_counts[provider]["deployments"].add(str(state.deployment_id))

    from src.models.infrastructure_state import ProviderSummary

    providers = [
        ProviderSummary(
            provider=p,
            resource_count=counts["total"],
            healthy_count=counts["healthy"],
            deployment_count=len(counts["deployments"]),
        )
        for p, counts in provider_counts.items()
    ]

    # Find last sync time
    last_synced = None
    for state in states:
        sync_time = getattr(state, "last_synced_at", None)
        if sync_time and (last_synced is None or sync_time > last_synced):
            last_synced = sync_time

    drift_count = sum(1 for s in states if getattr(s, "drift_detected", False))

    return InfrastructureDashboard(
        providers=providers,
        total_deployments=len({str(s.deployment_id) for s in states}),
        total_resources=len(states),
        healthy_resources=sum(1 for s in states if getattr(s, "is_healthy", True)),
        drift_count=drift_count,
        last_synced_at=last_synced,
    )


@router.post("/sync", response_model=SyncResponse)
async def sync_infrastructure(
    request: SyncRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> SyncResponse:
    """Trigger infrastructure state sync.

    Args:
        request: Sync request parameters
        current_user: Authenticated user

    Returns:
        Sync operation summary
    """
    from src.workers.state_sync_worker import sync_deployment_state

    errors = []
    synced = 0

    if request.deployment_ids:
        # Sync specific deployments
        for deployment_id in request.deployment_ids:
            try:
                result = await sync_deployment_state(str(deployment_id), force=request.force)
                if result.get("success"):
                    synced += 1
                else:
                    errors.append(
                        {
                            "deployment_id": str(deployment_id),
                            "error": result.get("error"),
                        }
                    )
            except Exception as e:
                errors.append(
                    {
                        "deployment_id": str(deployment_id),
                        "error": str(e),
                    }
                )
    else:
        # Sync all user infrastructure
        from src.workers.state_sync_worker import sync_user_infrastructure

        user_uuid = await current_user.get_db_user_id()
        if user_uuid:
            result = await sync_user_infrastructure(str(user_uuid))
            synced = result.get("total_synced", 0)
            errors = result.get("failures", [])

    return SyncResponse(
        synced_count=synced,
        errors=errors,
        synced_at=datetime.now(UTC),
    )


@router.get("/drift/{deployment_id}", response_model=DriftCheckResponse)
async def check_drift(
    deployment_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> DriftCheckResponse:
    """Check for infrastructure drift in a deployment.

    Args:
        deployment_id: Deployment identifier
        current_user: Authenticated user

    Returns:
        Drift check results
    """
    from src.services.state_service import StateService

    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deployment not found",
        )

    user_id = str(user_uuid)
    state_service = StateService(user_id)

    # Verify deployment belongs to user
    state = await state_service.get_deployment_state(str(deployment_id))
    if not state or str(state.user_id) != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deployment not found",
        )

    result = await state_service.check_deployment_drift(str(deployment_id))

    return DriftCheckResponse(
        deployment_id=str(deployment_id),
        has_drift=result.has_drift,
        checked_at=result.checked_at,
        differences=[{"field": d.field, "expected": d.expected, "actual": d.actual} for d in result.differences],
    )


@router.post("/export", response_model=InfrastructureExportResponse)
async def export_infrastructure(
    request: InfrastructureExportRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> InfrastructureExportResponse:
    """Export infrastructure state.

    Args:
        request: Export request parameters
        current_user: Authenticated user

    Returns:
        Export with download URL
    """
    # Export functionality not yet implemented
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Export functionality is not yet available",
    )


@router.get("/exports", response_model=ExportListResponse)
async def list_exports(
    current_user: AuthenticatedUser = Depends(get_current_user),
    limit: int = Query(default=50, le=100),
) -> ExportListResponse:
    """List previous exports.

    Args:
        current_user: Authenticated user
        limit: Maximum results

    Returns:
        List of previous exports
    """
    # Export history not yet implemented
    return ExportListResponse(exports=[], total=0)


@router.get("/exports/{export_id}/download")
async def download_export(
    export_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Download a previously created export.

    Args:
        export_id: Export identifier
        current_user: Authenticated user

    Returns:
        Export file content
    """
    # Export downloads not yet implemented
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Export not found",
    )


@router.delete("/exports/{export_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_export(
    export_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete an export.

    Args:
        export_id: Export identifier
        current_user: Authenticated user
    """
    # Export deletion not yet implemented
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Export not found",
    )


# Helper functions


def _state_to_dict(state: Any) -> dict[str, Any]:
    """Convert state object to dictionary."""
    # Get resources if available
    resources = getattr(state, "resources", [])
    resource_data = [r.model_dump() if hasattr(r, "model_dump") else r for r in resources]

    return {
        "id": str(state.id),
        "deployment_id": str(state.deployment_id),
        "provider": state.provider,
        "resources": resource_data,
        "is_healthy": getattr(state, "is_healthy", True),
        "has_drift": getattr(state, "drift_detected", False),
        "last_synced_at": getattr(state, "last_synced_at", datetime.now(UTC)).isoformat(),
    }


def _export_to_dict(export: Any) -> dict[str, Any]:
    """Convert export record to dictionary."""
    return {
        "id": str(export.id),
        "format": export.format,
        "content_type": getattr(export, "content_type", "application/json"),
        "created_at": export.created_at.isoformat(),
        "size_bytes": getattr(export, "size_bytes", 0),
        "download_url": getattr(export, "download_url", None),
    }
