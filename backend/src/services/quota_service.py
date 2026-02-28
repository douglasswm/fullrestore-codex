"""
Quota enforcement service.
T056 [US1] - Resource limit checking and enforcement.
"""

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from src.exceptions import QuotaExceededError


class UserQuota(BaseModel):
    """User quota information."""

    user_id: str
    tier: str = "free"
    deployments_limit: int
    deployments_used: int
    deployments_remaining: int
    repositories_limit: int
    repositories_used: int
    concurrent_deployments_limit: int
    concurrent_deployments_active: int
    reset_at: datetime | None = None


class QuotaCheckResult(BaseModel):
    """Result of a quota check."""

    allowed: bool
    quota_type: str
    current: int
    limit: int
    message: str | None = None


class QuotaService:
    """Service for managing user quotas."""

    # Tier limits
    TIER_LIMITS: dict[str, dict[str, int]] = {
        "free": {
            "deployments_per_month": 3,
            "repositories": 5,
            "concurrent_deployments": 1,
        },
        "starter": {
            "deployments_per_month": 25,
            "repositories": 25,
            "concurrent_deployments": 3,
        },
        "professional": {
            "deployments_per_month": 100,
            "repositories": 100,
            "concurrent_deployments": 10,
        },
        "enterprise": {
            "deployments_per_month": -1,  # Unlimited
            "repositories": -1,
            "concurrent_deployments": -1,
        },
    }

    def __init__(self) -> None:
        # In production, this would use a database
        self._user_usage: dict[str, dict[str, Any]] = {}

    def _get_tier_limits(self, tier: str) -> dict[str, int]:
        """Get limits for a tier.

        Args:
            tier: User tier name

        Returns:
            Dict of limits for the tier
        """
        return self.TIER_LIMITS.get(tier, self.TIER_LIMITS["free"])

    def _get_user_usage(self, user_id: str) -> dict[str, Any]:
        """Get or initialize user usage data.

        Args:
            user_id: User identifier

        Returns:
            User usage data dict
        """
        if user_id not in self._user_usage:
            self._user_usage[user_id] = {
                "tier": "free",
                "deployments_this_month": 0,
                "repositories": 0,
                "active_deployments": 0,
                "month_start": datetime.now(UTC).replace(day=1),
            }
        return self._user_usage[user_id]

    def _reset_monthly_if_needed(self, user_id: str) -> None:
        """Reset monthly counters if new month.

        Args:
            user_id: User identifier
        """
        usage = self._get_user_usage(user_id)
        now = datetime.now(UTC)
        month_start = usage.get("month_start")

        if month_start and (now.year > month_start.year or now.month > month_start.month):
            usage["deployments_this_month"] = 0
            usage["month_start"] = now.replace(day=1)

    async def get_user_quota(self, user_id: str) -> UserQuota:
        """Get current quota status for a user.

        Args:
            user_id: User identifier

        Returns:
            Current quota information
        """
        self._reset_monthly_if_needed(user_id)
        usage = self._get_user_usage(user_id)
        tier = usage.get("tier", "free")
        limits = self._get_tier_limits(tier)

        deployments_limit = limits["deployments_per_month"]
        deployments_used = usage.get("deployments_this_month", 0)

        # Calculate remaining (-1 means unlimited)
        if deployments_limit == -1:
            deployments_remaining = -1  # Unlimited
        else:
            deployments_remaining = max(0, deployments_limit - deployments_used)

        # Calculate reset time (first of next month)
        now = datetime.now(UTC)
        if now.month == 12:
            reset_at = now.replace(year=now.year + 1, month=1, day=1, hour=0, minute=0, second=0)
        else:
            reset_at = now.replace(month=now.month + 1, day=1, hour=0, minute=0, second=0)

        return UserQuota(
            user_id=user_id,
            tier=tier,
            deployments_limit=deployments_limit,
            deployments_used=deployments_used,
            deployments_remaining=deployments_remaining,
            repositories_limit=limits["repositories"],
            repositories_used=usage.get("repositories", 0),
            concurrent_deployments_limit=limits["concurrent_deployments"],
            concurrent_deployments_active=usage.get("active_deployments", 0),
            reset_at=reset_at,
        )

    async def check_deployment_quota(self, user_id: str) -> QuotaCheckResult:
        """Check if user can create a new deployment.

        Args:
            user_id: User identifier

        Returns:
            Quota check result

        Raises:
            QuotaExceededError: If deployment limit reached
        """
        self._reset_monthly_if_needed(user_id)
        usage = self._get_user_usage(user_id)
        tier = usage.get("tier", "free")
        limits = self._get_tier_limits(tier)

        deployments_limit = limits["deployments_per_month"]
        deployments_used = usage.get("deployments_this_month", 0)

        # Unlimited tier
        if deployments_limit == -1:
            return QuotaCheckResult(
                allowed=True,
                quota_type="deployments",
                current=deployments_used,
                limit=deployments_limit,
            )

        if deployments_used >= deployments_limit:
            raise QuotaExceededError(
                f"Monthly deployment limit ({deployments_limit}) reached. Upgrade your plan or wait for quota reset."
            )

        return QuotaCheckResult(
            allowed=True,
            quota_type="deployments",
            current=deployments_used,
            limit=deployments_limit,
        )

    async def check_concurrent_quota(self, user_id: str) -> QuotaCheckResult:
        """Check if user can run another concurrent deployment.

        Args:
            user_id: User identifier

        Returns:
            Quota check result

        Raises:
            QuotaExceededError: If concurrent limit reached
        """
        usage = self._get_user_usage(user_id)
        tier = usage.get("tier", "free")
        limits = self._get_tier_limits(tier)

        concurrent_limit = limits["concurrent_deployments"]
        active = usage.get("active_deployments", 0)

        # Unlimited tier
        if concurrent_limit == -1:
            return QuotaCheckResult(
                allowed=True,
                quota_type="concurrent_deployments",
                current=active,
                limit=concurrent_limit,
            )

        if active >= concurrent_limit:
            raise QuotaExceededError(
                f"Concurrent deployment limit ({concurrent_limit}) reached. Wait for current deployments to complete."
            )

        return QuotaCheckResult(
            allowed=True,
            quota_type="concurrent_deployments",
            current=active,
            limit=concurrent_limit,
        )

    async def check_repository_quota(self, user_id: str) -> QuotaCheckResult:
        """Check if user can add another repository.

        Args:
            user_id: User identifier

        Returns:
            Quota check result

        Raises:
            QuotaExceededError: If repository limit reached
        """
        usage = self._get_user_usage(user_id)
        tier = usage.get("tier", "free")
        limits = self._get_tier_limits(tier)

        repo_limit = limits["repositories"]
        repos_used = usage.get("repositories", 0)

        # Unlimited tier
        if repo_limit == -1:
            return QuotaCheckResult(
                allowed=True,
                quota_type="repositories",
                current=repos_used,
                limit=repo_limit,
            )

        if repos_used >= repo_limit:
            raise QuotaExceededError(
                f"Repository limit ({repo_limit}) reached. Remove unused repositories or upgrade your plan."
            )

        return QuotaCheckResult(
            allowed=True,
            quota_type="repositories",
            current=repos_used,
            limit=repo_limit,
        )

    async def increment_deployment_count(self, user_id: str) -> None:
        """Increment deployment count for user.

        Args:
            user_id: User identifier
        """
        self._reset_monthly_if_needed(user_id)
        usage = self._get_user_usage(user_id)
        usage["deployments_this_month"] = usage.get("deployments_this_month", 0) + 1

    async def increment_active_deployments(self, user_id: str) -> None:
        """Increment active deployment count.

        Args:
            user_id: User identifier
        """
        usage = self._get_user_usage(user_id)
        usage["active_deployments"] = usage.get("active_deployments", 0) + 1

    async def decrement_active_deployments(self, user_id: str) -> None:
        """Decrement active deployment count.

        Args:
            user_id: User identifier
        """
        usage = self._get_user_usage(user_id)
        active = usage.get("active_deployments", 0)
        usage["active_deployments"] = max(0, active - 1)

    async def increment_repository_count(self, user_id: str) -> None:
        """Increment repository count for user.

        Args:
            user_id: User identifier
        """
        usage = self._get_user_usage(user_id)
        usage["repositories"] = usage.get("repositories", 0) + 1

    async def decrement_repository_count(self, user_id: str) -> None:
        """Decrement repository count for user.

        Args:
            user_id: User identifier
        """
        usage = self._get_user_usage(user_id)
        repos = usage.get("repositories", 0)
        usage["repositories"] = max(0, repos - 1)

    async def set_user_tier(self, user_id: str, tier: str) -> None:
        """Set user's subscription tier.

        Args:
            user_id: User identifier
            tier: Tier name (free, starter, professional, enterprise)
        """
        if tier not in self.TIER_LIMITS:
            raise ValueError(f"Invalid tier: {tier}")

        usage = self._get_user_usage(user_id)
        usage["tier"] = tier

    async def check_batch_quota(self, user_id: str, batch_size: int) -> QuotaCheckResult:
        """Check if user has enough quota for a batch deployment.

        Args:
            user_id: User identifier
            batch_size: Number of deployments in batch

        Returns:
            Quota check result

        Raises:
            QuotaExceededError: If batch exceeds remaining quota
        """
        self._reset_monthly_if_needed(user_id)
        usage = self._get_user_usage(user_id)
        tier = usage.get("tier", "free")
        limits = self._get_tier_limits(tier)

        deployments_limit = limits["deployments_per_month"]
        deployments_used = usage.get("deployments_this_month", 0)

        # Unlimited tier
        if deployments_limit == -1:
            return QuotaCheckResult(
                allowed=True,
                quota_type="batch_deployments",
                current=deployments_used,
                limit=deployments_limit,
            )

        remaining = deployments_limit - deployments_used

        if batch_size > remaining:
            raise QuotaExceededError(
                message=f"Batch size {batch_size} exceeds remaining quota of {remaining}",
                quota_type="deployments",
                current=deployments_used + batch_size,
                limit=deployments_limit,
            )

        return QuotaCheckResult(
            allowed=True,
            quota_type="batch_deployments",
            current=deployments_used,
            limit=deployments_limit,
            message=f"{remaining} deployments remaining after batch",
        )

    async def get_remaining_deployments(self, user_id: str) -> int:
        """Get number of remaining deployments for a user.

        Args:
            user_id: User identifier

        Returns:
            Number of remaining deployments (-1 if unlimited)
        """
        self._reset_monthly_if_needed(user_id)
        usage = self._get_user_usage(user_id)
        tier = usage.get("tier", "free")
        limits = self._get_tier_limits(tier)

        deployments_limit = limits["deployments_per_month"]
        deployments_used = usage.get("deployments_this_month", 0)

        if deployments_limit == -1:
            return -1  # Unlimited

        return max(0, deployments_limit - deployments_used)


# Singleton instance
quota_service = QuotaService()
