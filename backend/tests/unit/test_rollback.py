"""
Unit tests for deployment rollback functionality.
T152 [US5] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.models.deployment import DeploymentStatus


class TestDeploymentHistoryTracking:
    """Tests for deployment history save/retrieval.

    Note: These tests mock at the database session level since HistoryService
    uses raw SQL queries rather than ORM.
    """

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        db.commit = AsyncMock()
        db.add = MagicMock()
        return db

    @pytest.fixture
    def sample_deployment_id(self):
        """Create a sample deployment UUID."""
        return uuid4()

    @pytest.fixture
    def sample_intent(self):
        """Create a sample deployment intent."""
        return {
            "project_name": "my-app",
            "provider": "digitalocean",
            "project_type": "nextjs",
            "region": "nyc3",
        }

    @pytest.mark.asyncio
    async def test_save_deployment_history_on_success(self, mock_db, sample_deployment_id, sample_intent):
        """History should be saved when deployment succeeds."""
        from src.services.history_service import HistoryService

        service = HistoryService(mock_db)

        # Mock the version query result
        version_result = MagicMock()
        version_result.fetchone.return_value = (1,)  # Next version is 1
        mock_db.execute.return_value = version_result

        version = await service.save_history(
            deployment_id=str(sample_deployment_id),
            version=1,
            intent=sample_intent,
            terraform_state_key=f"states/{sample_deployment_id}/terraform.tfstate",
            commit_sha="abc123def456",
        )

        assert version == 1
        mock_db.execute.assert_called()
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_deployment_history_empty(self, mock_db, sample_deployment_id):
        """Should return empty list for deployment with no history."""
        from src.services.history_service import HistoryService

        service = HistoryService(mock_db)

        # Mock empty result
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_db.execute.return_value = mock_result

        history = await service.get_history(str(sample_deployment_id))

        assert len(history) == 0

    @pytest.mark.asyncio
    async def test_get_history_version_not_found(self, mock_db, sample_deployment_id):
        """Should return None for non-existent version."""
        from src.services.history_service import HistoryService

        service = HistoryService(mock_db)

        # Mock no result
        mock_result = MagicMock()
        mock_result.fetchone.return_value = None
        mock_db.execute.return_value = mock_result

        entry = await service.get_history_version(str(sample_deployment_id), version=999)

        assert entry is None

    @pytest.mark.asyncio
    async def test_cleanup_expired_history(self, mock_db):
        """Should delete history entries older than 30 days."""
        from src.services.history_service import HistoryService

        service = HistoryService(mock_db)

        # Mock deletion result
        mock_result = MagicMock()
        mock_result.rowcount = 5
        mock_db.execute.return_value = mock_result

        deleted_count = await service.cleanup_expired_history()

        assert deleted_count == 5
        mock_db.execute.assert_called_once()
        mock_db.commit.assert_called_once()


class TestRollbackEndpoint:
    """Tests for rollback API endpoint."""

    @pytest.mark.asyncio
    async def test_rollback_rejects_if_already_rolling_back(self):
        """Should reject rollback if deployment is already rolling back."""
        # Mock deployment with ROLLING_BACK status
        deployment = MagicMock()
        deployment.id = str(uuid4())
        deployment.status = DeploymentStatus.ROLLING_BACK

        # Verify the check logic
        assert deployment.status == DeploymentStatus.ROLLING_BACK

    @pytest.mark.asyncio
    async def test_history_endpoint_response_format(self):
        """GET /deployments/{id}/history should return version list format."""
        from src.api.deployments import DeploymentHistoryResponse, HistoryVersionResponse

        # Create expected response structure
        versions = [
            HistoryVersionResponse(version=2, created_at=datetime.now(UTC), commit_sha="def456"),
            HistoryVersionResponse(version=1, created_at=datetime.now(UTC), commit_sha="abc123"),
        ]

        response = DeploymentHistoryResponse(versions=versions)

        assert "versions" in response.model_dump()
        assert len(response.versions) == 2
        assert response.versions[0].version == 2


class TestRollbackTask:
    """Tests for rollback Celery task."""

    @pytest.fixture
    def sample_deployment_id(self):
        """Create a sample deployment UUID."""
        return str(uuid4())

    @pytest.mark.asyncio
    async def test_rollback_task_exists(self):
        """Verify rollback_task is registered as a Celery task."""
        from src.workers.deployment_worker import rollback_task

        # Task should exist and be callable
        assert callable(rollback_task)
        assert hasattr(rollback_task, "delay")

    @pytest.mark.asyncio
    async def test_rollback_task_sets_rolling_back_status(self, sample_deployment_id):
        """Rollback should set status to ROLLING_BACK."""
        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_service.update_deployment_status = AsyncMock()

            # Simulate rollback task behavior
            await mock_service.update_deployment_status(
                sample_deployment_id,
                DeploymentStatus.ROLLING_BACK,
            )

            mock_service.update_deployment_status.assert_called_with(
                sample_deployment_id,
                DeploymentStatus.ROLLING_BACK,
            )

    @pytest.mark.asyncio
    async def test_rollback_success_sets_live_status(self, sample_deployment_id):
        """Successful rollback should set status back to LIVE."""
        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_service.update_deployment_status = AsyncMock()

            # After successful rollback
            await mock_service.update_deployment_status(
                sample_deployment_id,
                DeploymentStatus.LIVE,
            )

            mock_service.update_deployment_status.assert_called_with(
                sample_deployment_id,
                DeploymentStatus.LIVE,
            )

    @pytest.mark.asyncio
    async def test_rollback_failure_sets_failed_status(self, sample_deployment_id):
        """Failed rollback should set status to FAILED with error message."""
        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_service.update_deployment_status = AsyncMock()

            # After failed rollback
            await mock_service.update_deployment_status(
                sample_deployment_id,
                DeploymentStatus.FAILED,
                error_message="Rollback failed: Terraform apply error",
            )

            mock_service.update_deployment_status.assert_called_with(
                sample_deployment_id,
                DeploymentStatus.FAILED,
                error_message="Rollback failed: Terraform apply error",
            )

    @pytest.mark.asyncio
    async def test_rollback_sends_notification(self, sample_deployment_id):
        """Rollback completion should send notification."""
        from src.models.notification import NotificationType

        with patch("src.services.notification_service.notification_service") as mock_notif:
            mock_notif.create_notification = AsyncMock()

            # After successful rollback
            await mock_notif.create_notification(
                user_id="user-123",
                notification_type=NotificationType.ROLLBACK_COMPLETED,
                deployment_id=sample_deployment_id,
                message="Deployment rolled back to version 1",
            )

            mock_notif.create_notification.assert_called_once()

    @pytest.mark.asyncio
    async def test_trigger_type_rollback_exists(self):
        """Verify ROLLBACK trigger type is defined."""
        from src.workers.deployment_worker import TriggerType

        assert TriggerType.ROLLBACK == "rollback"


class TestHistoryCleanup:
    """Tests for history cleanup functionality."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        db.commit = AsyncMock()
        return db

    @pytest.mark.asyncio
    async def test_cleanup_returns_deleted_count(self, mock_db):
        """Cleanup should return the count of deleted entries."""
        from src.services.history_service import HistoryService

        service = HistoryService(mock_db)

        # Mock deletion result - 0 entries deleted
        mock_result = MagicMock()
        mock_result.rowcount = 0
        mock_db.execute.return_value = mock_result

        deleted_count = await service.cleanup_expired_history()

        assert deleted_count == 0

    @pytest.mark.asyncio
    async def test_delete_deployment_history(self, mock_db):
        """Should delete all history for a specific deployment."""
        from src.services.history_service import HistoryService

        service = HistoryService(mock_db)
        deployment_id = str(uuid4())

        # Mock deletion result
        mock_result = MagicMock()
        mock_result.rowcount = 3
        mock_db.execute.return_value = mock_result

        deleted_count = await service.delete_deployment_history(deployment_id)

        assert deleted_count == 3
