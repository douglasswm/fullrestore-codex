"""
Deployment Log Pydantic models.
"""

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field


class LogType(str, Enum):
    """Log entry type."""

    STDOUT = "stdout"
    STDERR = "stderr"
    SYSTEM = "system"


class DeploymentLogEntry(BaseModel):
    """Single log entry."""

    id: UUID = Field(..., description="Unique log entry identifier")
    deployment_id: UUID = Field(..., description="Associated deployment ID")
    log_type: LogType = Field(..., description="Type of log entry")
    line: str = Field(..., description="Log line content")
    timestamp: datetime = Field(..., description="Log entry timestamp")

    model_config = {"from_attributes": True}


class DeploymentLogCreate(BaseModel):
    """Model for creating a log entry."""

    deployment_id: UUID
    log_type: LogType
    line: str


class DeploymentLogsResponse(BaseModel):
    """Response for deployment logs query."""

    logs: list[DeploymentLogEntry] = Field(default_factory=list)
    total_count: int = Field(default=0, description="Total number of log entries")
    has_more: bool = Field(default=False, description="Whether more logs exist")


class DeploymentLogsQuery(BaseModel):
    """Query parameters for fetching logs."""

    log_type: LogType | None = Field(default=None, description="Filter by log type")
    limit: int = Field(default=1000, ge=1, le=10000, description="Maximum entries to return")
    offset: int = Field(default=0, ge=0, description="Number of entries to skip")
    since: datetime | None = Field(default=None, description="Only logs after this timestamp")
