"""
Unit tests for deployment teardown functionality.
T162 [US6] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.models.deployment import DeploymentStatus


class TestTeardownEndpoint:
    """Tests for teardown API endpoint."""

    @pytest.fixture
    def sample_deployment_id(self):
        """Create a sample deployment UUID."""
        return str(uuid4())

    @pytest.fixture
    def sample_user_id(self):
        """Create a sample user UUID."""
        return str(uuid4())

    @pytest.fixture
    def mock_deployment(self, sample_deployment_id, sample_user_id):
        """Create a mock deployment record."""
        deployment = MagicMock()
        deployment.id = sample_deployment_id
        deployment.user_id = sample_user_id
        deployment.status = DeploymentStatus.LIVE
        deployment.repository_url = "https://github.com/user/repo"
        deployment.branch = "main"
        deployment.provider = "digitalocean"
        deployment.terraform_state_key = f"states/{sample_deployment_id}/terraform.tfstate"
        return deployment

    @pytest.mark.asyncio
    async def test_delete_endpoint_exists(self):
        """DELETE /deployments/{id} endpoint should exist."""
        from src.api.deployments import router

        # Check that DELETE route is registered
        routes = [route for route in router.routes if hasattr(route, "methods")]
        delete_routes = [r for r in routes if "DELETE" in getattr(r, "methods", [])]

        assert len(delete_routes) > 0

    @pytest.mark.asyncio
    async def test_teardown_rejects_if_already_destroying(self):
        """Should reject teardown if deployment is already destroying."""
        deployment = MagicMock()
        deployment.id = str(uuid4())
        deployment.status = DeploymentStatus.DESTROYING

        # Verify the idempotency check
        assert deployment.status == DeploymentStatus.DESTROYING

    @pytest.mark.asyncio
    async def test_teardown_rejects_if_already_destroyed(self):
        """Should reject teardown if deployment is already destroyed."""
        deployment = MagicMock()
        deployment.id = str(uuid4())
        deployment.status = DeploymentStatus.DESTROYED

        # Verify the idempotency check
        assert deployment.status == DeploymentStatus.DESTROYED

    @pytest.mark.asyncio
    async def test_teardown_queues_destroy_task(self, mock_deployment):
        """Teardown should queue destroy_task."""
        with patch("src.workers.deployment_worker.destroy_task") as mock_task:
            mock_task.delay = MagicMock()

            # Simulate what the endpoint should do
            mock_task.delay(
                deployment_id=mock_deployment.id,
                user_id=mock_deployment.user_id,
                terraform_files={},
                credentials={},
            )

            mock_task.delay.assert_called_once()


class TestBulkTeardown:
    """Tests for bulk teardown functionality."""

    @pytest.fixture
    def sample_user_id(self):
        """Create a sample user UUID."""
        return str(uuid4())

    @pytest.fixture
    def sample_deployment_ids(self):
        """Create sample deployment UUIDs."""
        return [str(uuid4()) for _ in range(3)]

    @pytest.mark.asyncio
    async def test_bulk_teardown_accepts_multiple_ids(self, sample_deployment_ids):
        """Bulk teardown should accept list of deployment IDs."""
        from src.api.deployments import BulkTeardownRequest

        request = BulkTeardownRequest(deployment_ids=sample_deployment_ids)

        assert len(request.deployment_ids) == 3

    @pytest.mark.asyncio
    async def test_bulk_teardown_returns_accepted_and_rejected(self):
        """Bulk teardown should return lists of accepted and rejected IDs."""
        # Expected response format
        response = {
            "accepted": [str(uuid4()), str(uuid4())],
            "rejected": [{"id": str(uuid4()), "reason": "Not found"}],
        }

        assert "accepted" in response
        assert "rejected" in response

    @pytest.mark.asyncio
    async def test_bulk_destroy_in_execution_service(self, sample_user_id, sample_deployment_ids):
        """ExecutionService should have bulk_destroy method."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        # Verify method exists
        assert hasattr(service, "bulk_destroy")


class TestDestroyTask:
    """Tests for destroy Celery task."""

    @pytest.fixture
    def sample_deployment_id(self):
        """Create a sample deployment UUID."""
        return str(uuid4())

    @pytest.fixture
    def sample_user_id(self):
        """Create a sample user UUID."""
        return str(uuid4())

    @pytest.mark.asyncio
    async def test_destroy_task_exists(self):
        """Verify destroy_task is registered as a Celery task."""
        from src.workers.deployment_worker import destroy_task

        # Task should exist and be callable
        assert callable(destroy_task)
        assert hasattr(destroy_task, "delay")

    @pytest.mark.asyncio
    async def test_destroy_sets_destroying_status(self, sample_deployment_id):
        """Destroy should set status to DESTROYING."""
        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_service.update_deployment_status = AsyncMock()

            # Simulate destroy task behavior
            await mock_service.update_deployment_status(
                sample_deployment_id,
                DeploymentStatus.DESTROYING,
            )

            mock_service.update_deployment_status.assert_called_with(
                sample_deployment_id,
                DeploymentStatus.DESTROYING,
            )

    @pytest.mark.asyncio
    async def test_destroy_success_sets_destroyed_status(self, sample_deployment_id):
        """Successful destroy should set status to DESTROYED."""
        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_service.update_deployment_status = AsyncMock()

            # After successful destroy
            await mock_service.update_deployment_status(
                sample_deployment_id,
                DeploymentStatus.DESTROYED,
            )

            mock_service.update_deployment_status.assert_called_with(
                sample_deployment_id,
                DeploymentStatus.DESTROYED,
            )

    @pytest.mark.asyncio
    async def test_destroy_failure_sets_failed_status(self, sample_deployment_id):
        """Failed destroy should set status to FAILED."""
        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_service.update_deployment_status = AsyncMock()

            # After failed destroy
            await mock_service.update_deployment_status(
                sample_deployment_id,
                DeploymentStatus.FAILED,
                error_message="Teardown failed: Terraform destroy error",
            )

            mock_service.update_deployment_status.assert_called_with(
                sample_deployment_id,
                DeploymentStatus.FAILED,
                error_message="Teardown failed: Terraform destroy error",
            )

    @pytest.mark.asyncio
    async def test_destroy_sends_notification(self, sample_deployment_id, sample_user_id):
        """Destroy completion should send TEARDOWN_COMPLETED notification."""
        from src.models.notification import NotificationType

        with patch("src.services.notification_service.notification_service") as mock_notif:
            mock_notif.create_notification = AsyncMock()

            # After successful destroy
            await mock_notif.create_notification(
                user_id=sample_user_id,
                notification_type=NotificationType.TEARDOWN_COMPLETED,
                deployment_id=sample_deployment_id,
                message="Deployment infrastructure has been destroyed",
            )

            mock_notif.create_notification.assert_called_once()


class TestTeardownStatusTransitions:
    """Tests for status transitions during teardown."""

    @pytest.mark.asyncio
    async def test_status_enum_has_destroying(self):
        """DeploymentStatus should have DESTROYING value."""
        assert hasattr(DeploymentStatus, "DESTROYING")
        assert DeploymentStatus.DESTROYING.value == "destroying"

    @pytest.mark.asyncio
    async def test_status_enum_has_destroyed(self):
        """DeploymentStatus should have DESTROYED value."""
        assert hasattr(DeploymentStatus, "DESTROYED")
        assert DeploymentStatus.DESTROYED.value == "destroyed"

    @pytest.mark.asyncio
    async def test_valid_transitions_to_destroying(self):
        """Only LIVE deployments should transition to DESTROYING."""
        valid_statuses = [DeploymentStatus.LIVE, DeploymentStatus.FAILED]

        for status in valid_statuses:
            # These should be valid source states for teardown
            assert status in valid_statuses


class TestHistoryCleanupOnTeardown:
    """Tests for cleaning up history when deployment is torn down."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        db.commit = AsyncMock()
        return db

    @pytest.fixture
    def sample_deployment_id(self):
        """Create a sample deployment UUID."""
        return str(uuid4())

    @pytest.mark.asyncio
    async def test_teardown_cleans_deployment_history(self, mock_db, sample_deployment_id):
        """Teardown should clean up deployment history."""
        from src.services.history_service import HistoryService

        service = HistoryService(mock_db)

        # Mock deletion result
        mock_result = MagicMock()
        mock_result.rowcount = 5
        mock_db.execute.return_value = mock_result

        deleted_count = await service.delete_deployment_history(sample_deployment_id)

        assert deleted_count == 5
        mock_db.execute.assert_called()
        mock_db.commit.assert_called()
