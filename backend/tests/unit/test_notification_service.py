"""
Unit tests for notification service.
T123 [US3] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest


class TestNotificationCreation:
    """Tests for creating notifications."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.add = MagicMock()
        return db

    @pytest.mark.asyncio
    async def test_create_deployment_started_notification(self, mock_db):
        """Should create notification for deployment started."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        notification = await service.create_notification(
            user_id="user-123",
            type="deployment_started",
            title="Deployment Started",
            message="Deploying my-app to DigitalOcean",
            metadata={"deployment_id": "deploy-123", "provider": "digitalocean"},
        )

        assert notification.type == "deployment_started"
        assert notification.user_id == "user-123"
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_deployment_completed_notification(self, mock_db):
        """Should create notification for deployment completed."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        notification = await service.create_notification(
            user_id="user-123",
            type="deployment_completed",
            title="Deployment Successful",
            message="my-app is now live at https://my-app.ondigitalocean.app",
            metadata={
                "deployment_id": "deploy-123",
                "live_url": "https://my-app.ondigitalocean.app",
            },
        )

        assert notification.type == "deployment_completed"
        assert "live_url" in notification.metadata

    @pytest.mark.asyncio
    async def test_create_deployment_failed_notification(self, mock_db):
        """Should create notification for deployment failure."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        notification = await service.create_notification(
            user_id="user-123",
            type="deployment_failed",
            title="Deployment Failed",
            message="Deployment of my-app failed: Resource limit exceeded",
            metadata={
                "deployment_id": "deploy-123",
                "error": "Resource limit exceeded",
            },
        )

        assert notification.type == "deployment_failed"
        assert "error" in notification.metadata

    @pytest.mark.asyncio
    async def test_create_drift_alert_notification(self, mock_db):
        """Should create notification for infrastructure drift."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        notification = await service.create_notification(
            user_id="user-123",
            type="drift_detected",
            title="Drift Detected",
            message="Infrastructure drift detected in my-app",
            metadata={
                "deployment_id": "deploy-123",
                "drifted_fields": ["instance_size", "env_count"],
            },
        )

        assert notification.type == "drift_detected"
        assert "drifted_fields" in notification.metadata


class TestNotificationRetrieval:
    """Tests for retrieving notifications."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        return db

    @pytest.mark.asyncio
    async def test_get_user_notifications(self, mock_db):
        """Should retrieve all notifications for a user."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [
            MagicMock(
                id=uuid4(),
                type="deployment_completed",
                read=False,
                created_at=datetime.now(UTC),
            ),
            MagicMock(
                id=uuid4(),
                type="drift_detected",
                read=True,
                created_at=datetime.now(UTC),
            ),
        ]
        mock_db.execute.return_value = mock_result

        notifications = await service.get_notifications("user-123")

        assert len(notifications) == 2
        mock_db.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_unread_notifications(self, mock_db):
        """Should retrieve only unread notifications."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [
            MagicMock(id=uuid4(), read=False),
        ]
        mock_db.execute.return_value = mock_result

        notifications = await service.get_notifications("user-123", unread_only=True)

        assert all(not n.read for n in notifications)

    @pytest.mark.asyncio
    async def test_get_notifications_paginated(self, mock_db):
        """Should support pagination for notifications."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [MagicMock(id=uuid4()) for _ in range(10)]
        mock_db.execute.return_value = mock_result

        notifications = await service.get_notifications("user-123", limit=10, offset=0)

        assert len(notifications) == 10

    @pytest.mark.asyncio
    async def test_get_notifications_by_type(self, mock_db):
        """Should filter notifications by type."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [
            MagicMock(id=uuid4(), type="deployment_completed"),
        ]
        mock_db.execute.return_value = mock_result

        notifications = await service.get_notifications("user-123", notification_type="deployment_completed")

        assert all(n.type == "deployment_completed" for n in notifications)

    @pytest.mark.asyncio
    async def test_get_unread_count(self, mock_db):
        """Should return count of unread notifications."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        mock_result = MagicMock()
        mock_result.scalar.return_value = 5
        mock_db.execute.return_value = mock_result

        count = await service.get_unread_count("user-123")

        assert count == 5


class TestNotificationManagement:
    """Tests for managing notification state."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        db.commit = AsyncMock()
        return db

    @pytest.mark.asyncio
    async def test_mark_notification_as_read(self, mock_db):
        """Should mark a notification as read."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)
        notification_id = uuid4()

        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = MagicMock(id=notification_id, read=False)
        mock_db.execute.return_value = mock_result

        await service.mark_as_read("user-123", str(notification_id))

        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_mark_all_as_read(self, mock_db):
        """Should mark all notifications as read for a user."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        await service.mark_all_as_read("user-123")

        mock_db.execute.assert_called()
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_notification(self, mock_db):
        """Should delete a notification."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)
        notification_id = uuid4()

        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = MagicMock(id=notification_id)
        mock_db.execute.return_value = mock_result

        await service.delete_notification("user-123", str(notification_id))

        mock_db.commit.assert_called()

    @pytest.mark.asyncio
    async def test_delete_old_notifications(self, mock_db):
        """Should delete notifications older than specified days."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        deleted_count = await service.delete_old_notifications("user-123", days_old=30)

        mock_db.execute.assert_called()
        assert isinstance(deleted_count, int)


class TestNotificationHelpers:
    """Tests for notification helper methods."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        db.commit = AsyncMock()
        db.add = MagicMock()
        return db

    @pytest.mark.asyncio
    async def test_send_deployment_started(self, mock_db):
        """Should create deployment started notification."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        with patch.object(service, "create_notification", new_callable=AsyncMock) as mock_create:
            mock_create.return_value = MagicMock(type="deployment_started")

            await service.send_deployment_started(
                user_id="user-123",
                deployment_id="deploy-123",
                repository_name="my-app",
                provider="digitalocean",
            )

            mock_create.assert_called_once()
            call_kwargs = mock_create.call_args[1]
            assert call_kwargs["type"] == "deployment_started"

    @pytest.mark.asyncio
    async def test_send_deployment_completed(self, mock_db):
        """Should create deployment completed notification with URL."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        with patch.object(service, "create_notification", new_callable=AsyncMock) as mock_create:
            mock_create.return_value = MagicMock(type="deployment_completed")

            await service.send_deployment_completed(
                user_id="user-123",
                deployment_id="deploy-123",
                repository_name="my-app",
                live_url="https://my-app.ondigitalocean.app",
            )

            mock_create.assert_called_once()
            call_kwargs = mock_create.call_args[1]
            assert call_kwargs["type"] == "deployment_completed"
            assert "live_url" in call_kwargs["metadata"]

    @pytest.mark.asyncio
    async def test_send_deployment_failed(self, mock_db):
        """Should create deployment failed notification with error."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        with patch.object(service, "create_notification", new_callable=AsyncMock) as mock_create:
            mock_create.return_value = MagicMock(type="deployment_failed")

            await service.send_deployment_failed(
                user_id="user-123",
                deployment_id="deploy-123",
                repository_name="my-app",
                error="Terraform apply failed",
            )

            mock_create.assert_called_once()
            call_kwargs = mock_create.call_args[1]
            assert call_kwargs["type"] == "deployment_failed"
            assert "error" in call_kwargs["metadata"]

    @pytest.mark.asyncio
    async def test_send_drift_alert(self, mock_db):
        """Should create drift alert notification."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        with patch.object(service, "create_notification", new_callable=AsyncMock) as mock_create:
            mock_create.return_value = MagicMock(type="drift_detected")

            await service.send_drift_alert(
                user_id="user-123",
                deployment_id="deploy-123",
                repository_name="my-app",
                drifted_fields=["instance_size", "env_count"],
            )

            mock_create.assert_called_once()
            call_kwargs = mock_create.call_args[1]
            assert call_kwargs["type"] == "drift_detected"


class TestNotificationWebSocket:
    """Tests for real-time notification delivery."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        db.commit = AsyncMock()
        db.add = MagicMock()
        return db

    @pytest.mark.asyncio
    async def test_broadcast_notification(self, mock_db):
        """Should broadcast notification to connected WebSocket clients."""
        from src.services.notification_service import NotificationService

        service = NotificationService(mock_db)

        with patch("src.services.notification_service.websocket_manager") as mock_ws:
            mock_ws.broadcast_to_user = AsyncMock()

            notification = MagicMock(
                id=uuid4(),
                type="deployment_completed",
                title="Deployment Successful",
            )

            await service.broadcast_notification("user-123", notification)

            mock_ws.broadcast_to_user.assert_called_once_with(
                "user-123",
                {
                    "type": "notification",
                    "data": notification.model_dump(),
                },
            )
