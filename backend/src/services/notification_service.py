"""
Notification service.
T132 [US3] - In-app notifications for deployment events.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from src.models.notification import (
    Notification,
    NotificationType,
)


class NotificationService:
    """Service for managing user notifications."""

    def __init__(self, db: Any) -> None:
        """Initialize notification service.

        Args:
            db: Database session
        """
        self._db = db

    async def create_notification(
        self,
        user_id: str,
        type: str,
        title: str,
        message: str,
        metadata: dict[str, Any] | None = None,
    ) -> Notification:
        """Create a new notification.

        Args:
            user_id: Target user ID
            type: Notification type
            title: Notification title
            message: Notification message
            metadata: Additional metadata

        Returns:
            Created notification
        """
        notification = Notification(
            id=uuid4(),
            user_id=UUID(user_id),
            type=NotificationType(type),
            title=title,
            message=message,
            read=False,
            created_at=datetime.now(UTC),
        )

        # Store metadata separately if needed
        if metadata:
            notification.metadata = metadata  # type: ignore

        self._db.add(notification)
        await self._db.commit()
        await self._db.refresh(notification)

        return notification

    async def get_notifications(
        self,
        user_id: str,
        unread_only: bool = False,
        notification_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Notification]:
        """Get notifications for a user.

        Args:
            user_id: User identifier
            unread_only: Filter to unread only
            notification_type: Filter by type
            limit: Maximum results
            offset: Pagination offset

        Returns:
            List of notifications
        """
        from sqlalchemy import select

        query = select(Notification).where(Notification.user_id == user_id)

        if unread_only:
            query = query.where(Notification.read == False)  # noqa: E712

        if notification_type:
            query = query.where(Notification.type == notification_type)

        query = query.order_by(Notification.created_at.desc())
        query = query.limit(limit).offset(offset)

        result = await self._db.execute(query)
        return list(result.scalars().all())

    async def get_unread_count(self, user_id: str) -> int:
        """Get count of unread notifications.

        Args:
            user_id: User identifier

        Returns:
            Number of unread notifications
        """
        from sqlalchemy import func, select

        result = await self._db.execute(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.read == False,  # noqa: E712
            )
        )
        return result.scalar() or 0

    async def mark_as_read(self, user_id: str, notification_id: str) -> None:
        """Mark a notification as read.

        Args:
            user_id: User identifier
            notification_id: Notification identifier
        """
        from sqlalchemy import select

        result = await self._db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )
        notification = result.scalars().first()

        if notification:
            notification.read = True
            await self._db.commit()

    async def mark_all_as_read(self, user_id: str) -> int:
        """Mark all notifications as read for a user.

        Args:
            user_id: User identifier

        Returns:
            Number of notifications marked as read
        """
        from sqlalchemy import update

        result = await self._db.execute(
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.read == False,  # noqa: E712
            )
            .values(read=True)
        )
        await self._db.commit()
        return result.rowcount

    async def delete_notification(self, user_id: str, notification_id: str) -> None:
        """Delete a notification.

        Args:
            user_id: User identifier
            notification_id: Notification identifier
        """
        from sqlalchemy import delete, select

        result = await self._db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )
        notification = result.scalars().first()

        if notification:
            await self._db.execute(delete(Notification).where(Notification.id == notification_id))
            await self._db.commit()

    async def delete_old_notifications(self, user_id: str, days_old: int = 30) -> int:
        """Delete notifications older than specified days.

        Args:
            user_id: User identifier
            days_old: Age threshold in days

        Returns:
            Number of deleted notifications
        """
        from sqlalchemy import delete

        cutoff = datetime.now(UTC) - timedelta(days=days_old)

        result = await self._db.execute(
            delete(Notification).where(
                Notification.user_id == user_id,
                Notification.created_at < cutoff,
            )
        )
        await self._db.commit()
        return result.rowcount

    # Helper methods for specific notification types

    async def send_deployment_started(
        self,
        user_id: str,
        deployment_id: str,
        repository_name: str,
        provider: str,
    ) -> Notification:
        """Send deployment started notification.

        Args:
            user_id: User identifier
            deployment_id: Deployment identifier
            repository_name: Repository name
            provider: Cloud provider

        Returns:
            Created notification
        """
        return await self.create_notification(
            user_id=user_id,
            type="deployment_started",
            title="Deployment Started",
            message=f"Deploying {repository_name} to {provider}",
            metadata={
                "deployment_id": deployment_id,
                "repository_name": repository_name,
                "provider": provider,
            },
        )

    async def send_deployment_completed(
        self,
        user_id: str,
        deployment_id: str,
        repository_name: str,
        live_url: str,
    ) -> Notification:
        """Send deployment completed notification.

        Args:
            user_id: User identifier
            deployment_id: Deployment identifier
            repository_name: Repository name
            live_url: Live deployment URL

        Returns:
            Created notification
        """
        return await self.create_notification(
            user_id=user_id,
            type="deployment_completed",
            title="Deployment Successful",
            message=f"{repository_name} is now live at {live_url}",
            metadata={
                "deployment_id": deployment_id,
                "repository_name": repository_name,
                "live_url": live_url,
            },
        )

    async def send_deployment_failed(
        self,
        user_id: str,
        deployment_id: str,
        repository_name: str,
        error: str,
    ) -> Notification:
        """Send deployment failed notification.

        Args:
            user_id: User identifier
            deployment_id: Deployment identifier
            repository_name: Repository name
            error: Error message

        Returns:
            Created notification
        """
        return await self.create_notification(
            user_id=user_id,
            type="deployment_failed",
            title="Deployment Failed",
            message=f"Deployment of {repository_name} failed: {error}",
            metadata={
                "deployment_id": deployment_id,
                "repository_name": repository_name,
                "error": error,
            },
        )

    async def send_drift_alert(
        self,
        user_id: str,
        deployment_id: str,
        repository_name: str,
        drifted_fields: list[str],
    ) -> Notification:
        """Send drift detection notification.

        Args:
            user_id: User identifier
            deployment_id: Deployment identifier
            repository_name: Repository name
            drifted_fields: List of fields that drifted

        Returns:
            Created notification
        """
        return await self.create_notification(
            user_id=user_id,
            type="drift_detected",
            title="Drift Detected",
            message=f"Configuration drift detected in {repository_name}",
            metadata={
                "deployment_id": deployment_id,
                "repository_name": repository_name,
                "drifted_fields": drifted_fields,
            },
        )

    async def broadcast_notification(self, user_id: str, notification: Notification) -> None:
        """Broadcast notification to connected WebSocket clients.

        Args:
            user_id: User identifier
            notification: Notification to broadcast
        """
        from src.services import websocket_manager

        await websocket_manager.broadcast_to_user(
            user_id,
            {
                "type": "notification",
                "data": notification.model_dump(),
            },
        )


# Singleton instance (will be initialized with DB session per request)
notification_service: NotificationService | None = None
