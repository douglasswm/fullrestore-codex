"""Codex App Server shared models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID


class TurnStatus(str, Enum):
    """Durable turn lifecycle states."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class CodexTurnRecord:
    """Durable turn record mapped from codex_turns."""

    turn_id: UUID
    thread_id: UUID
    user_id: UUID
    status: TurnStatus
    celery_task_id: str | None
    user_message_id: UUID | None
    assistant_message_id: UUID | None
    error: str | None
    started_at: datetime
    completed_at: datetime | None

    def to_payload(self) -> dict[str, Any]:
        """Serialize to JSON-compatible payload."""
        return {
            "turn_id": str(self.turn_id),
            "thread_id": str(self.thread_id),
            "status": self.status.value,
            "user_message_id": str(self.user_message_id) if self.user_message_id else None,
            "assistant_message_id": str(self.assistant_message_id) if self.assistant_message_id else None,
            "error": self.error,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
