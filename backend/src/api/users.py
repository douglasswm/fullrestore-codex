"""
Users API router.
Handles user profile and onboarding endpoints.
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from src.api.middleware.auth import CurrentUser
from src.api.middleware.rate_limit import GeneralRateLimit
from src.config.database import get_db_for_user

router = APIRouter(prefix="/users", tags=["users"])
logger = logging.getLogger(__name__)


class OnboardingStatus(BaseModel):
    """User onboarding status."""

    onboarding_completed: bool = False
    onboarding_completed_at: datetime | None = None

    # Step completion status
    has_github_app_installed: bool = False
    has_provider_credentials: bool = False
    has_state_storage: bool = False
    has_repository: bool = False
    has_deployment: bool = False

    # Suggested next step
    next_step: str | None = None


class CompleteOnboardingRequest(BaseModel):
    """Request to mark onboarding as complete."""

    pass  # No additional fields needed


@router.get("/me/onboarding-status", response_model=OnboardingStatus)
async def get_onboarding_status(
    current_user: CurrentUser,
    _rate_limit: GeneralRateLimit = None,
) -> OnboardingStatus:
    """Get current user's onboarding status.

    Returns progress through the onboarding wizard and suggests the next step.

    Args:
        current_user: Authenticated user

    Returns:
        Onboarding status with step completion
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    async with get_db_for_user(user_uuid) as conn:
        # Get user and related data
        user_row = await conn.fetchrow(
            """
            SELECT
                onboarding_completed_at,
                github_app_installation_id,
                state_storage_config IS NOT NULL as has_state_storage
            FROM users
            WHERE id = $1
            """,
            user_uuid,
        )

        if not user_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        # Check for provider credentials
        cred_count = await conn.fetchval(
            "SELECT COUNT(*) FROM provider_credentials WHERE user_id = $1 AND is_valid = true",
            user_uuid,
        )
        has_provider_credentials = (cred_count or 0) > 0

        # Check for repositories
        repo_count = await conn.fetchval(
            "SELECT COUNT(*) FROM repositories WHERE user_id = $1",
            user_uuid,
        )
        has_repository = (repo_count or 0) > 0

        # Check for deployments
        deployment_count = await conn.fetchval(
            "SELECT COUNT(*) FROM deployments WHERE user_id = $1",
            user_uuid,
        )
        has_deployment = (deployment_count or 0) > 0

    # Build status
    onboarding_completed_at = user_row.get("onboarding_completed_at")
    has_github_app = user_row.get("github_app_installation_id") is not None
    has_state_storage = user_row.get("has_state_storage", False)

    # Determine next step
    next_step = None
    if not has_github_app:
        next_step = "install_github_app"
    elif not has_provider_credentials:
        next_step = "add_provider_credentials"
    elif not has_state_storage:
        next_step = "configure_state_storage"
    elif not has_repository:
        next_step = "connect_repository"
    elif not has_deployment:
        next_step = "create_deployment"
    else:
        next_step = None  # Onboarding complete

    return OnboardingStatus(
        onboarding_completed=onboarding_completed_at is not None,
        onboarding_completed_at=onboarding_completed_at,
        has_github_app_installed=has_github_app,
        has_provider_credentials=has_provider_credentials,
        has_state_storage=has_state_storage,
        has_repository=has_repository,
        has_deployment=has_deployment,
        next_step=next_step,
    )


@router.post("/me/complete-onboarding")
async def complete_onboarding(
    current_user: CurrentUser,
    _rate_limit: GeneralRateLimit = None,
) -> dict[str, str]:
    """Mark onboarding as complete for current user.

    This endpoint is called when the user finishes the onboarding wizard.
    It sets the onboarding_completed_at timestamp.

    Args:
        current_user: Authenticated user

    Returns:
        Confirmation message
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    now = datetime.now(UTC)

    async with get_db_for_user(user_uuid) as conn:
        await conn.execute(
            """
            UPDATE users
            SET onboarding_completed_at = $1, updated_at = $2
            WHERE id = $3
            """,
            now,
            now,
            user_uuid,
        )

    logger.info(f"Onboarding completed for user {str(user_uuid)[:8]}...")

    return {"message": "Onboarding completed successfully"}
