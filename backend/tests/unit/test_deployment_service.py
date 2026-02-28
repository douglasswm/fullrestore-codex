"""
Unit tests for deployment_service.
Cycle 3 Test Coverage - Deployment persistence layer.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.models.deployment import DeploymentStatus
from src.services.deployment_service import DeploymentRecord, DeploymentService


class TestDeploymentCRUD:
    """Test deployment CRUD operations."""

    @pytest.fixture
    def mock_redis(self):
        """Create mock Redis client."""
        redis = MagicMock()
        redis.set = AsyncMock()
        redis.get = AsyncMock()
        redis.delete = AsyncMock()
        redis.zadd = AsyncMock()
        redis.zrem = AsyncMock()
        redis.zrevrange = AsyncMock()
        return redis

    @pytest.fixture
    def service(self, mock_redis):
        """Fresh service with mocked Redis."""
        service = DeploymentService()
        service._redis = mock_redis
        return service

    @pytest.fixture
    def sample_record(self):
        """Sample deployment record for testing."""
        return DeploymentRecord(
            id="deploy-123",
            user_id="user-456",
            repository_url="https://github.com/test/repo",
            branch="main",
            provider="digitalocean",
            status=DeploymentStatus.PENDING,
            created_at=datetime.now(UTC),
        )

    @pytest.mark.asyncio
    async def test_save_deployment_creates_record(self, service, mock_redis, sample_record):
        """New record stored in Redis."""
        await service.save_deployment(sample_record)

        mock_redis.set.assert_called_once()
        call_args = mock_redis.set.call_args
        # Verify key format
        assert "deployment:deploy-123" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_save_deployment_updates_timestamp(self, service, mock_redis, sample_record):
        """updated_at auto-set."""
        original_updated = sample_record.updated_at
        await service.save_deployment(sample_record)

        # Record should have updated_at set
        assert sample_record.updated_at is not None
        # If it was None before, it should be set now
        if original_updated is None:
            assert sample_record.updated_at is not None

    @pytest.mark.asyncio
    async def test_save_deployment_sets_ttl(self, service, mock_redis, sample_record):
        """30-day TTL applied."""
        await service.save_deployment(sample_record)

        call_kwargs = mock_redis.set.call_args[1]
        assert call_kwargs["ex"] == 86400 * 30  # 30 days

    @pytest.mark.asyncio
    async def test_save_deployment_adds_to_user_index(self, service, mock_redis, sample_record):
        """Deployment added to user's deployment list."""
        await service.save_deployment(sample_record)

        mock_redis.zadd.assert_called_once()
        call_args = mock_redis.zadd.call_args
        assert f"user:deployments:{sample_record.user_id}" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_get_deployment_success(self, service, mock_redis, sample_record):
        """Returns DeploymentRecord by ID."""
        mock_redis.get.return_value = sample_record.model_dump_json()

        result = await service.get_deployment("deploy-123")

        assert result is not None
        assert result.id == "deploy-123"
        assert result.repository_url == "https://github.com/test/repo"

    @pytest.mark.asyncio
    async def test_get_deployment_not_found(self, service, mock_redis):
        """Returns None for missing ID."""
        mock_redis.get.return_value = None

        result = await service.get_deployment("nonexistent")

        assert result is None

    @pytest.mark.asyncio
    async def test_get_deployment_handles_exception(self, service, mock_redis):
        """Returns None on Redis error."""
        mock_redis.get.side_effect = Exception("Redis connection error")

        result = await service.get_deployment("deploy-123")

        assert result is None

    @pytest.mark.asyncio
    async def test_get_user_deployments_paginated(self, service, mock_redis):
        """Respects limit and offset."""
        # Return 2 deployment IDs
        mock_redis.zrevrange.return_value = [b"deploy-1", b"deploy-2"]

        # Mock get_deployment to return records
        records = [
            DeploymentRecord(
                id=f"deploy-{i}",
                user_id="user-456",
                repository_url=f"https://github.com/test/repo{i}",
                branch="main",
                provider="digitalocean",
                status=DeploymentStatus.LIVE,
                created_at=datetime.now(UTC),
            )
            for i in [1, 2]
        ]

        mock_redis.get.side_effect = [r.model_dump_json() for r in records]

        result = await service.get_user_deployments("user-456", limit=10, offset=0)

        assert len(result) == 2
        # Verify zrevrange called with correct params
        mock_redis.zrevrange.assert_called_once()
        call_args = mock_redis.zrevrange.call_args[0]
        assert call_args[1] == 0  # offset
        assert call_args[2] == 9  # offset + limit - 1

    @pytest.mark.asyncio
    async def test_get_user_deployments_sorted(self, service, mock_redis):
        """Newest first (descending)."""
        mock_redis.zrevrange.return_value = [b"deploy-2", b"deploy-1"]

        records = [
            DeploymentRecord(
                id="deploy-2",
                user_id="user-456",
                repository_url="https://github.com/test/repo2",
                branch="main",
                provider="digitalocean",
                status=DeploymentStatus.LIVE,
                created_at=datetime.now(UTC),
            ),
            DeploymentRecord(
                id="deploy-1",
                user_id="user-456",
                repository_url="https://github.com/test/repo1",
                branch="main",
                provider="digitalocean",
                status=DeploymentStatus.LIVE,
                created_at=datetime.now(UTC),
            ),
        ]

        mock_redis.get.side_effect = [r.model_dump_json() for r in records]

        result = await service.get_user_deployments("user-456")

        # zrevrange ensures descending order
        assert result[0].id == "deploy-2"
        assert result[1].id == "deploy-1"

    @pytest.mark.asyncio
    async def test_get_user_deployments_empty(self, service, mock_redis):
        """Returns empty list for new user."""
        mock_redis.zrevrange.return_value = []

        result = await service.get_user_deployments("new-user")

        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_delete_deployment_success(self, service, mock_redis):
        """Removes record and index entry."""
        result = await service.delete_deployment("deploy-123", "user-456")

        assert result is True
        mock_redis.delete.assert_called_once_with("deployment:deploy-123")
        mock_redis.zrem.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_deployment_handles_exception(self, service, mock_redis):
        """Returns False on Redis error."""
        mock_redis.delete.side_effect = Exception("Redis connection error")

        result = await service.delete_deployment("deploy-123", "user-456")

        assert result is False


class TestStatusTransitions:
    """Test deployment status transitions."""

    @pytest.fixture
    def mock_redis(self):
        """Create mock Redis client."""
        redis = MagicMock()
        redis.set = AsyncMock()
        redis.get = AsyncMock()
        redis.zadd = AsyncMock()
        return redis

    @pytest.fixture
    def service(self, mock_redis):
        """Fresh service with mocked Redis."""
        service = DeploymentService()
        service._redis = mock_redis
        return service

    @pytest.fixture
    def pending_record(self):
        """Sample pending deployment record."""
        return DeploymentRecord(
            id="deploy-123",
            user_id="user-456",
            repository_url="https://github.com/test/repo",
            branch="main",
            provider="digitalocean",
            status=DeploymentStatus.PENDING,
            created_at=datetime.now(UTC),
        )

    @pytest.mark.asyncio
    async def test_update_status_pending_to_analyzing(self, service, mock_redis, pending_record):
        """Status transitions correctly."""
        mock_redis.get.return_value = pending_record.model_dump_json()

        result = await service.update_deployment_status(
            deployment_id="deploy-123",
            status=DeploymentStatus.ANALYZING,
        )

        assert result is not None
        assert result.status == DeploymentStatus.ANALYZING

    @pytest.mark.asyncio
    async def test_update_status_sets_live_url(self, service, mock_redis, pending_record):
        """live_url set when provided."""
        mock_redis.get.return_value = pending_record.model_dump_json()

        result = await service.update_deployment_status(
            deployment_id="deploy-123",
            status=DeploymentStatus.LIVE,
            live_url="https://app.example.com",
        )

        assert result.live_url == "https://app.example.com"

    @pytest.mark.asyncio
    async def test_update_status_sets_error_message(self, service, mock_redis, pending_record):
        """error_message set on failure."""
        mock_redis.get.return_value = pending_record.model_dump_json()

        result = await service.update_deployment_status(
            deployment_id="deploy-123",
            status=DeploymentStatus.FAILED,
            error_message="Terraform apply failed",
        )

        assert result.error_message == "Terraform apply failed"

    @pytest.mark.asyncio
    async def test_update_status_sets_completed_at(self, service, mock_redis, pending_record):
        """completed_at set for LIVE status."""
        mock_redis.get.return_value = pending_record.model_dump_json()

        result = await service.update_deployment_status(
            deployment_id="deploy-123",
            status=DeploymentStatus.LIVE,
        )

        assert result.completed_at is not None

    @pytest.mark.asyncio
    async def test_update_status_sets_outputs(self, service, mock_redis, pending_record):
        """outputs set when provided."""
        mock_redis.get.return_value = pending_record.model_dump_json()

        outputs = {"app_id": "12345", "live_url": "https://app.example.com"}

        result = await service.update_deployment_status(
            deployment_id="deploy-123",
            status=DeploymentStatus.LIVE,
            outputs=outputs,
        )

        assert result.outputs == outputs

    @pytest.mark.asyncio
    async def test_update_status_not_found(self, service, mock_redis):
        """Returns None for missing deployment."""
        mock_redis.get.return_value = None

        result = await service.update_deployment_status(
            deployment_id="nonexistent",
            status=DeploymentStatus.LIVE,
        )

        assert result is None
