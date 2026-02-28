"""
Unit tests for quota_service.
T046 [US1] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from uuid import uuid4

import pytest

from src.exceptions import QuotaExceededError
from src.services.quota_service import QuotaService


class TestQuotaService:
    """Test quota enforcement service."""

    @pytest.mark.asyncio
    async def test_get_user_quota(self) -> None:
        """Get quota status for a user."""
        service = QuotaService()
        user_id = str(uuid4())

        quota = await service.get_user_quota(user_id)

        # New user should have free tier defaults
        assert quota.user_id == user_id
        assert quota.tier == "free"
        assert quota.deployments_limit == 3  # Free tier limit
        assert quota.deployments_used == 0
        assert quota.deployments_remaining == 3

    @pytest.mark.asyncio
    async def test_check_deployment_quota_under_limit(self) -> None:
        """User under deployment limit should be allowed."""
        service = QuotaService()
        user_id = str(uuid4())

        result = await service.check_deployment_quota(user_id)

        assert result.allowed is True
        assert result.quota_type == "deployments"

    @pytest.mark.asyncio
    async def test_check_deployment_quota_at_limit(self) -> None:
        """User at deployment limit should be blocked."""
        service = QuotaService()
        user_id = str(uuid4())

        # Use up all deployments
        for _ in range(3):  # Free tier limit
            await service.increment_deployment_count(user_id)

        with pytest.raises(QuotaExceededError):
            await service.check_deployment_quota(user_id)

    @pytest.mark.asyncio
    async def test_check_concurrent_quota_under_limit(self) -> None:
        """User under concurrent limit should be allowed."""
        service = QuotaService()
        user_id = str(uuid4())

        result = await service.check_concurrent_quota(user_id)

        assert result.allowed is True
        assert result.quota_type == "concurrent_deployments"

    @pytest.mark.asyncio
    async def test_check_concurrent_quota_at_limit(self) -> None:
        """User at concurrent deployment limit should be blocked."""
        service = QuotaService()
        user_id = str(uuid4())

        # Use up all concurrent slots (free tier = 1)
        await service.increment_active_deployments(user_id)

        with pytest.raises(QuotaExceededError):
            await service.check_concurrent_quota(user_id)

    @pytest.mark.asyncio
    async def test_check_repository_quota_under_limit(self) -> None:
        """User under repository limit should be allowed."""
        service = QuotaService()
        user_id = str(uuid4())

        result = await service.check_repository_quota(user_id)

        assert result.allowed is True
        assert result.quota_type == "repositories"


class TestQuotaUpdates:
    """Test quota usage updates."""

    @pytest.mark.asyncio
    async def test_increment_deployment_count(self) -> None:
        """Deployment count should increment."""
        service = QuotaService()
        user_id = str(uuid4())

        await service.increment_deployment_count(user_id)

        quota = await service.get_user_quota(user_id)
        assert quota.deployments_used == 1

    @pytest.mark.asyncio
    async def test_increment_active_deployments(self) -> None:
        """Active deployment count should increment."""
        service = QuotaService()
        user_id = str(uuid4())

        await service.increment_active_deployments(user_id)

        quota = await service.get_user_quota(user_id)
        assert quota.concurrent_deployments_active == 1

    @pytest.mark.asyncio
    async def test_decrement_active_deployments(self) -> None:
        """Active count should decrement when deployment completes."""
        service = QuotaService()
        user_id = str(uuid4())

        await service.increment_active_deployments(user_id)
        await service.decrement_active_deployments(user_id)

        quota = await service.get_user_quota(user_id)
        assert quota.concurrent_deployments_active == 0

    @pytest.mark.asyncio
    async def test_increment_repository_count(self) -> None:
        """Repository count should increment."""
        service = QuotaService()
        user_id = str(uuid4())

        await service.increment_repository_count(user_id)

        quota = await service.get_user_quota(user_id)
        assert quota.repositories_used == 1


class TestTierLimits:
    """Test tier-based quota limits."""

    @pytest.mark.asyncio
    async def test_free_tier_limits(self) -> None:
        """Free tier should have limited quotas."""
        service = QuotaService()

        limits = service._get_tier_limits("free")

        assert limits["deployments_per_month"] == 3
        assert limits["repositories"] == 5
        assert limits["concurrent_deployments"] == 1

    @pytest.mark.asyncio
    async def test_professional_tier_limits(self) -> None:
        """Professional tier should have higher limits."""
        service = QuotaService()

        limits = service._get_tier_limits("professional")

        assert limits["deployments_per_month"] == 100
        assert limits["repositories"] == 100
        assert limits["concurrent_deployments"] == 10

    @pytest.mark.asyncio
    async def test_enterprise_tier_unlimited(self) -> None:
        """Enterprise tier should have unlimited quotas."""
        service = QuotaService()

        limits = service._get_tier_limits("enterprise")

        # -1 means unlimited
        assert limits["deployments_per_month"] == -1
        assert limits["repositories"] == -1
        assert limits["concurrent_deployments"] == -1

    @pytest.mark.asyncio
    async def test_set_user_tier(self) -> None:
        """User tier can be updated."""
        service = QuotaService()
        user_id = str(uuid4())

        await service.set_user_tier(user_id, "professional")

        quota = await service.get_user_quota(user_id)
        assert quota.tier == "professional"
        assert quota.deployments_limit == 100
