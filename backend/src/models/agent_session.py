"""Agent session model for persistent state."""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AgentMode(str, Enum):
    """Agent operating mode (Terraform-inspired naming).

    PLAN mode: Read-only operations, terraform plan only
    APPLY mode: Read-write operations, can terraform apply

    Note: ADVISOR and COMMANDER are deprecated aliases for backwards compatibility.
    Use PLAN and APPLY for new code.
    """

    PLAN = "PLAN"  # Read-only: terraform plan only
    APPLY = "APPLY"  # Read-write: can terraform apply

    # Deprecated aliases for backwards compatibility
    ADVISOR = "PLAN"  # Deprecated: use PLAN
    COMMANDER = "APPLY"  # Deprecated: use APPLY


class AgentStatus(str, Enum):
    """Agent session status."""

    INITIALIZING = "initializing"
    PLANNING = "planning"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    APPLYING = "applying"
    COMPLETED = "completed"
    FAILED = "failed"
    EXPIRED = "expired"


class AgentMemory(BaseModel):
    """Agent memory structure for persistence."""

    actions: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)


class AgentSession(BaseModel):
    """Agent session for persistent state machine."""

    id: UUID
    project_id: UUID | None = None
    deployment_id: UUID | None = None
    user_id: UUID
    mode: AgentMode = AgentMode.PLAN
    status: AgentStatus = AgentStatus.INITIALIZING
    memory: AgentMemory = Field(default_factory=AgentMemory)
    last_tool_call: dict[str, Any] | None = None
    plan_output: str | None = None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class AgentSessionCreate(BaseModel):
    """Request to create an agent session."""

    project_id: UUID | None = None
    deployment_id: UUID | None = None
    mode: AgentMode = AgentMode.PLAN


class AgentSessionUpdate(BaseModel):
    """Request to update agent session."""

    status: AgentStatus | None = None
    memory: AgentMemory | None = None
    last_tool_call: dict[str, Any] | None = None
    plan_output: str | None = None
