"""
Notification Pydantic models.
"""

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field


class NotificationType(str, Enum):
    """Notification types."""

    DEPLOYMENT_SUCCESS = "deployment_success"
    DEPLOYMENT_FAILED = "deployment_failed"
    DEPLOYMENT_STARTED = "deployment_started"
    DRIFT_DETECTED = "drift_detected"
    ROLLBACK_COMPLETED = "rollback_completed"
    TEARDOWN_COMPLETED = "teardown_completed"
    PROVIDER_OUTAGE = "provider_outage"
    QUOTA_WARNING = "quota_warning"


class NotificationBase(BaseModel):
    """Base notification model."""

    type: NotificationType = Field(..., description="Notification type")
    title: str = Field(..., min_length=1, max_length=200, description="Notification title")
    message: str = Field(..., min_length=1, max_length=1000, description="Notification message")
    deployment_id: UUID | None = Field(default=None, description="Related deployment ID")


class NotificationCreate(NotificationBase):
    """Model for creating a notification."""

    user_id: UUID = Field(..., description="Target user ID")


class Notification(NotificationBase):
    """Full notification model."""

    id: UUID = Field(..., description="Unique notification identifier")
    user_id: UUID = Field(..., description="Target user ID")
    read: bool = Field(default=False, description="Whether notification has been read")
    created_at: datetime = Field(..., description="Creation timestamp")

    model_config = {"from_attributes": True}


class NotificationList(BaseModel):
    """List of notifications with metadata."""

    notifications: list[Notification]
    unread_count: int = Field(default=0, description="Number of unread notifications")
    total: int = Field(default=0, description="Total notifications")


class NotificationMarkRead(BaseModel):
    """Request to mark notifications as read."""

    notification_ids: list[UUID] = Field(..., min_length=1, description="IDs to mark as read")


class NotificationMarkAllRead(BaseModel):
    """Response for marking all notifications as read."""

    marked_count: int = Field(..., description="Number of notifications marked as read")
