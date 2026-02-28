"""PostgreSQL repository for agent sessions."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar
from uuid import UUID

from src.config.database import get_db
from src.models.agent_session import AgentStatus

logger = logging.getLogger(__name__)


class AgentSessionRepository:
    """Repository for agent session persistence in PostgreSQL."""

    # Pagination limits to prevent DoS attacks
    MAX_LIMIT: ClassVar[int] = 100
    DEFAULT_LIMIT: ClassVar[int] = 10

    async def create(
        self,
        user_id: UUID,
        mode: str = "PLAN",
        project_id: UUID | None = None,
        deployment_id: UUID | None = None,
        ttl_hours: int = 1,
    ) -> dict[str, Any]:
        """Create a new agent session.

        Args:
            user_id: User ID
            mode: Agent mode (PLAN or APPLY)
            project_id: Optional project ID
            deployment_id: Optional deployment ID
            ttl_hours: Hours until session expires

        Returns:
            Created session record
        """
        expires_at = datetime.now(UTC) + timedelta(hours=ttl_hours)

        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO agent_sessions (
                    user_id, project_id, deployment_id, mode, expires_at
                )
                VALUES ($1, $2, $3, $4, $5)
                RETURNING *
                """,
                user_id,
                project_id,
                deployment_id,
                mode,
                expires_at,
            )
            return dict(row)

    async def get_by_id(self, session_id: UUID) -> dict[str, Any] | None:
        """Get session by ID.

        Args:
            session_id: Session UUID

        Returns:
            Session record or None
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM agent_sessions WHERE id = $1",
                session_id,
            )
            return dict(row) if row else None

    async def get_by_user(
        self,
        user_id: UUID,
        active_only: bool = True,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Get sessions for a user.

        Args:
            user_id: User ID
            active_only: Only return non-expired, non-completed sessions
            limit: Max records to return (clamped to MAX_LIMIT)

        Returns:
            List of session records
        """
        # Validate and clamp pagination parameters to prevent DoS
        limit = max(1, min(limit, self.MAX_LIMIT))

        async with get_db() as conn:
            if active_only:
                rows = await conn.fetch(
                    """
                    SELECT * FROM agent_sessions
                    WHERE user_id = $1
                      AND status NOT IN ($2, $3, $4)
                      AND expires_at > NOW()
                    ORDER BY created_at DESC
                    LIMIT $5
                    """,
                    user_id,
                    AgentStatus.COMPLETED.value,
                    AgentStatus.FAILED.value,
                    AgentStatus.EXPIRED.value,
                    limit,
                )
            else:
                rows = await conn.fetch(
                    """
                    SELECT * FROM agent_sessions
                    WHERE user_id = $1
                    ORDER BY created_at DESC
                    LIMIT $2
                    """,
                    user_id,
                    limit,
                )
            return [dict(row) for row in rows]

    async def update(
        self,
        session_id: UUID,
        status: str | None = None,
        memory: dict[str, Any] | None = None,
        last_tool_call: dict[str, Any] | None = None,
        plan_output: str | None = None,
    ) -> dict[str, Any] | None:
        """Update session fields.

        Args:
            session_id: Session ID
            status: New status
            memory: New memory state
            last_tool_call: Last tool call details
            plan_output: Plan output text

        Returns:
            Updated session or None
        """
        async with get_db() as conn:
            updates = ["updated_at = NOW()"]
            params: list[Any] = [session_id]
            param_idx = 2

            if status is not None:
                updates.append(f"status = ${param_idx}")
                params.append(status)
                param_idx += 1

            if memory is not None:
                updates.append(f"memory = ${param_idx}")
                params.append(memory)
                param_idx += 1

            if last_tool_call is not None:
                updates.append(f"last_tool_call = ${param_idx}")
                params.append(last_tool_call)
                param_idx += 1

            if plan_output is not None:
                updates.append(f"plan_output = ${param_idx}")
                params.append(plan_output)
                param_idx += 1

            query = f"""
                UPDATE agent_sessions
                SET {", ".join(updates)}
                WHERE id = $1
                RETURNING *
            """
            row = await conn.fetchrow(query, *params)
            return dict(row) if row else None

    async def delete(self, session_id: UUID) -> bool:
        """Delete a session.

        Args:
            session_id: Session ID

        Returns:
            True if deleted
        """
        async with get_db() as conn:
            result = await conn.execute(
                "DELETE FROM agent_sessions WHERE id = $1",
                session_id,
            )
            return str(result) == "DELETE 1"

    async def delete_expired(self) -> int:
        """Delete all expired sessions.

        Returns:
            Number of sessions deleted
        """
        async with get_db() as conn:
            result = await conn.execute("DELETE FROM agent_sessions WHERE expires_at < NOW()")
            # Parse "DELETE N" to get count
            if result and isinstance(result, str):
                parts = result.split()
                if len(parts) >= 2:
                    try:
                        return int(parts[-1])
                    except ValueError:
                        pass
            return 0

    async def expire_session(self, session_id: UUID) -> dict[str, Any] | None:
        """Mark a session as expired.

        Args:
            session_id: Session ID

        Returns:
            Updated session or None
        """
        return await self.update(session_id, status=AgentStatus.EXPIRED.value)


# Singleton instance
agent_session_repository = AgentSessionRepository()
