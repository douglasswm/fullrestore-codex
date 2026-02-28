"""
Quota API router.
T057 [US1] - Quota checking endpoint.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.middleware.auth import get_current_user
from src.services.quota_service import UserQuota, quota_service

router = APIRouter(prefix="/quotas", tags=["quotas"])


class QuotaResponse(BaseModel):
    """Response containing user quota information."""

    tier: str
    deployments: dict[str, int | str]
    repositories: dict[str, int | str]
    concurrent_deployments: dict[str, int | str]
    reset_at: str | None = None
    warning: str | None = None


@router.get("", response_model=QuotaResponse)
async def get_quota(
    current_user: dict = Depends(get_current_user),
) -> QuotaResponse:
    """Get current user's quota status.

    Returns quota limits and current usage for deployments,
    repositories, and concurrent deployments.
    """
    user_id = current_user["user_id"]
    quota = await quota_service.get_user_quota(user_id)

    # Determine if warning should be shown
    warning = None
    if quota.deployments_remaining != -1:  # Not unlimited
        if quota.deployments_remaining == 0:
            warning = "Deployment limit reached. Upgrade your plan to continue deploying."
        elif quota.deployments_remaining <= 2:
            warning = f"You have {quota.deployments_remaining} deployment(s) remaining this month."

    return QuotaResponse(
        tier=quota.tier,
        deployments={
            "used": quota.deployments_used,
            "limit": quota.deployments_limit if quota.deployments_limit != -1 else "unlimited",
            "remaining": quota.deployments_remaining if quota.deployments_remaining != -1 else "unlimited",
        },
        repositories={
            "used": quota.repositories_used,
            "limit": quota.repositories_limit if quota.repositories_limit != -1 else "unlimited",
        },
        concurrent_deployments={
            "active": quota.concurrent_deployments_active,
            "limit": quota.concurrent_deployments_limit if quota.concurrent_deployments_limit != -1 else "unlimited",
        },
        reset_at=quota.reset_at.isoformat() if quota.reset_at else None,
        warning=warning,
    )


@router.get("/me", response_model=UserQuota)
async def get_detailed_quota(
    current_user: dict = Depends(get_current_user),
) -> UserQuota:
    """Get detailed quota information for the current user.

    Returns the full UserQuota object with all fields.
    """
    user_id = current_user["user_id"]
    return await quota_service.get_user_quota(user_id)
