"""
Quota check middleware for resource limit enforcement.
"""

import logging
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from pydantic import BaseModel

from src.api.middleware.auth import CurrentUser
from src.config.database import get_db_for_user
from src.exceptions import RateLimitError

logger = logging.getLogger(__name__)


class QuotaUsage(BaseModel):
    """Current quota usage for a user."""

    current_deployments: int = 0
    current_repositories: int = 0
    active_deployments: int = 0  # Currently deploying


class QuotaLimits(BaseModel):
    """User quota limits."""

    max_deployments: int = 10
    max_repositories: int = 50
    max_concurrent_deployments: int = 3


class QuotaStatus(BaseModel):
    """Combined quota limits and usage."""

    limits: QuotaLimits
    usage: QuotaUsage
    can_deploy: bool = True
    can_add_repository: bool = True


async def get_quota_status(user_id: UUID) -> QuotaStatus:
    """
    Get current quota status for a user.

    Queries the database for actual counts of deployments and repositories.
    Uses RLS-protected connection to ensure tenant isolation.
    """
    try:
        async with get_db_for_user(user_id) as conn:
            # Get user's quota limits (if stored per-user)
            user_row = await conn.fetchrow(
                """
                SELECT quota_max_deployments, quota_max_repositories,
                       quota_max_concurrent_deployments
                FROM users WHERE id = $1
                """,
                user_id,
            )

            if user_row and all(
                v is not None
                for v in [
                    user_row.get("quota_max_deployments"),
                    user_row.get("quota_max_repositories"),
                    user_row.get("quota_max_concurrent_deployments"),
                ]
            ):
                limits = QuotaLimits(
                    max_deployments=user_row["quota_max_deployments"],
                    max_repositories=user_row["quota_max_repositories"],
                    max_concurrent_deployments=user_row["quota_max_concurrent_deployments"],
                )
            else:
                # Use default limits if user has no custom limits
                limits = QuotaLimits()

            # Count current live deployments
            deployment_count = await conn.fetchval(
                """
                SELECT COUNT(*) FROM deployments
                WHERE user_id = $1 AND status = 'live'
                """,
                str(user_id),
            )

            # Count repositories
            repo_count = await conn.fetchval(
                """
                SELECT COUNT(*) FROM repositories WHERE user_id = $1
                """,
                str(user_id),
            )

            # Count active deployments (in-progress statuses)
            active_count = await conn.fetchval(
                """
                SELECT COUNT(*) FROM deployments
                WHERE user_id = $1 AND status IN ('pending', 'provisioning', 'deploying', 'analyzing', 'generating')
                """,
                str(user_id),
            )

            usage = QuotaUsage(
                current_deployments=deployment_count or 0,
                current_repositories=repo_count or 0,
                active_deployments=active_count or 0,
            )

            return QuotaStatus(
                limits=limits,
                usage=usage,
                can_deploy=usage.current_deployments < limits.max_deployments
                and usage.active_deployments < limits.max_concurrent_deployments,
                can_add_repository=usage.current_repositories < limits.max_repositories,
            )

    except Exception as e:
        logger.warning(f"Failed to get quota status from database: {e}, using defaults")
        # Fall back to default limits and zero usage on error
        limits = QuotaLimits()
        usage = QuotaUsage()
        return QuotaStatus(
            limits=limits,
            usage=usage,
            can_deploy=True,
            can_add_repository=True,
        )


async def check_deployment_quota(current_user: CurrentUser) -> QuotaStatus:
    """
    Check if user can create a new deployment.
    Raises HTTPException if quota exceeded.
    """
    # Resolve external user ID to database UUID for RLS queries
    db_user_id = await current_user.get_db_user_id()
    if not db_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )
    status_obj = await get_quota_status(db_user_id)

    if not status_obj.can_deploy:
        if status_obj.usage.current_deployments >= status_obj.limits.max_deployments:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error": "quota_exceeded",
                    "message": f"Maximum deployment limit reached ({status_obj.limits.max_deployments})",
                    "current": status_obj.usage.current_deployments,
                    "limit": status_obj.limits.max_deployments,
                },
            )

        if status_obj.usage.active_deployments >= status_obj.limits.max_concurrent_deployments:
            # Use RateLimitError to get proper Retry-After header (NFR-002)
            raise RateLimitError(retry_after=30)

    return status_obj


async def check_repository_quota(current_user: CurrentUser) -> QuotaStatus:
    """
    Check if user can add a new repository.
    Raises HTTPException if quota exceeded.
    """
    # Resolve external user ID to database UUID for RLS queries
    db_user_id = await current_user.get_db_user_id()
    if not db_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )
    status_obj = await get_quota_status(db_user_id)

    if not status_obj.can_add_repository:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "quota_exceeded",
                "message": f"Maximum repository limit reached ({status_obj.limits.max_repositories})",
                "current": status_obj.usage.current_repositories,
                "limit": status_obj.limits.max_repositories,
            },
        )

    return status_obj


# Type aliases for dependency injection
DeploymentQuotaCheck = Annotated[QuotaStatus, Depends(check_deployment_quota)]
RepositoryQuotaCheck = Annotated[QuotaStatus, Depends(check_repository_quota)]
