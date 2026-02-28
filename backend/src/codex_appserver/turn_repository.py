"""Persistence layer for durable Codex App Server turns."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from src.codex_appserver.models import CodexTurnRecord, TurnStatus
from src.config.database import get_db

_TURN_COLUMNS = """id, thread_id, user_id, status, celery_task_id, user_message_id,
                   assistant_message_id, error, started_at, completed_at"""


class CodexTurnRepository:
    """CRUD helpers for codex_turns."""

    async def create(
        self,
        turn_id: UUID,
        thread_id: UUID,
        user_id: UUID,
        status: TurnStatus = TurnStatus.RUNNING,
        user_message_id: UUID | None = None,
        celery_task_id: str | None = None,
    ) -> CodexTurnRecord:
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                INSERT INTO codex_turns (
                    id, thread_id, user_id, status, user_message_id, celery_task_id
                )
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING {_TURN_COLUMNS}
                """,
                turn_id,
                thread_id,
                user_id,
                status.value,
                user_message_id,
                celery_task_id,
            )
        return self._row_to_record(row)

    async def get_by_id(self, turn_id: UUID) -> CodexTurnRecord | None:
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                SELECT {_TURN_COLUMNS}
                FROM codex_turns
                WHERE id = $1
                """,
                turn_id,
            )
        return self._row_to_record(row) if row else None

    async def set_celery_task_id(self, turn_id: UUID, celery_task_id: str) -> CodexTurnRecord | None:
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                UPDATE codex_turns
                SET celery_task_id = $2
                WHERE id = $1
                RETURNING {_TURN_COLUMNS}
                """,
                turn_id,
                celery_task_id,
            )
        return self._row_to_record(row) if row else None

    async def set_status(
        self,
        turn_id: UUID,
        status: TurnStatus,
        assistant_message_id: UUID | None = None,
        error: str | None = None,
    ) -> CodexTurnRecord | None:
        completed_at = datetime.now(UTC) if status in {TurnStatus.COMPLETED, TurnStatus.FAILED, TurnStatus.CANCELLED} else None
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                UPDATE codex_turns
                SET status = $2,
                    assistant_message_id = COALESCE($3, assistant_message_id),
                    error = $4,
                    completed_at = $5
                WHERE id = $1
                RETURNING {_TURN_COLUMNS}
                """,
                turn_id,
                status.value,
                assistant_message_id,
                error,
                completed_at,
            )
        return self._row_to_record(row) if row else None

    def _row_to_record(self, row) -> CodexTurnRecord:
        return CodexTurnRecord(
            turn_id=row["id"],
            thread_id=row["thread_id"],
            user_id=row["user_id"],
            status=TurnStatus(row["status"]),
            celery_task_id=row["celery_task_id"],
            user_message_id=row["user_message_id"],
            assistant_message_id=row["assistant_message_id"],
            error=row["error"],
            started_at=row["started_at"],
            completed_at=row["completed_at"],
        )


codex_turn_repository = CodexTurnRepository()
