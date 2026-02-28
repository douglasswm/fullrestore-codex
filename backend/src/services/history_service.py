"""
Deployment history tracking service.
T155 [US5] - Stores and retrieves deployment history for rollback functionality.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class DeploymentHistoryEntry(BaseModel):
    """Deployment history entry response model."""

    id: UUID
    deployment_id: UUID
    version: int
    deployment_intent: dict[str, Any]
    terraform_state_key: str | None = None
    commit_sha: str | None = None
    created_at: datetime
    expires_at: datetime

    model_config = {"from_attributes": True}


class HistoryVersionSummary(BaseModel):
    """Summary of a history version for the API."""

    version: int
    created_at: datetime
    commit_sha: str | None = None


class HistoryService:
    """Service for managing deployment history records."""

    # History retention period in days
    RETENTION_DAYS = 30

    def __init__(self, db: AsyncSession) -> None:
        """Initialize history service.

        Args:
            db: Async database session
        """
        self._db = db

    async def save_history(
        self,
        deployment_id: str,
        version: int | None,
        intent: dict[str, Any],
        terraform_state_key: str | None = None,
        commit_sha: str | None = None,
    ) -> int:
        """Save a new deployment history entry.

        Args:
            deployment_id: Deployment UUID
            version: Version number (auto-increments if None)
            intent: The DeploymentIntent as dict
            terraform_state_key: S3 key for Terraform state
            commit_sha: Git commit SHA

        Returns:
            The version number saved
        """
        # Auto-increment version if not provided
        if version is None:
            version = await self._get_next_version(deployment_id)

        # Calculate expiration date
        expires_at = datetime.now(UTC) + timedelta(days=self.RETENTION_DAYS)

        # Create history entry using raw SQL to avoid ORM issues
        history_id = uuid4()
        await self._db.execute(
            text("""
                INSERT INTO deployment_history
                (id, deployment_id, version, deployment_intent, terraform_state_key,
                 commit_sha, created_at, expires_at)
                VALUES (:id, :deployment_id, :version, :intent::jsonb, :state_key,
                        :commit_sha, :created_at, :expires_at)
            """),
            {
                "id": str(history_id),
                "deployment_id": deployment_id,
                "version": version,
                "intent": str(intent).replace("'", '"'),  # Convert to JSON string
                "state_key": terraform_state_key,
                "commit_sha": commit_sha,
                "created_at": datetime.now(UTC),
                "expires_at": expires_at,
            },
        )
        await self._db.commit()

        return version

    async def _get_next_version(self, deployment_id: str) -> int:
        """Get the next version number for a deployment.

        Args:
            deployment_id: Deployment UUID

        Returns:
            Next version number
        """
        result = await self._db.execute(
            text("""
                SELECT COALESCE(MAX(version), 0) + 1 as next_version
                FROM deployment_history
                WHERE deployment_id = :deployment_id
            """),
            {"deployment_id": deployment_id},
        )
        row = result.fetchone()
        return row[0] if row else 1

    async def get_history(self, deployment_id: str) -> list[DeploymentHistoryEntry]:
        """Get all history entries for a deployment.

        Args:
            deployment_id: Deployment UUID

        Returns:
            List of history entries, newest first
        """
        result = await self._db.execute(
            text("""
                SELECT id, deployment_id, version, deployment_intent,
                       terraform_state_key, commit_sha, created_at, expires_at
                FROM deployment_history
                WHERE deployment_id = :deployment_id
                ORDER BY version DESC
            """),
            {"deployment_id": deployment_id},
        )
        rows = result.fetchall()

        return [
            DeploymentHistoryEntry(
                id=UUID(row[0]) if isinstance(row[0], str) else row[0],
                deployment_id=UUID(row[1]) if isinstance(row[1], str) else row[1],
                version=row[2],
                deployment_intent=row[3] if isinstance(row[3], dict) else {},
                terraform_state_key=row[4],
                commit_sha=row[5],
                created_at=row[6],
                expires_at=row[7],
            )
            for row in rows
        ]

    async def get_history_version(self, deployment_id: str, version: int) -> DeploymentHistoryEntry | None:
        """Get a specific history version.

        Args:
            deployment_id: Deployment UUID
            version: Version number to retrieve

        Returns:
            History entry or None if not found
        """
        result = await self._db.execute(
            text("""
                SELECT id, deployment_id, version, deployment_intent,
                       terraform_state_key, commit_sha, created_at, expires_at
                FROM deployment_history
                WHERE deployment_id = :deployment_id AND version = :version
            """),
            {"deployment_id": deployment_id, "version": version},
        )
        row = result.fetchone()

        if not row:
            return None

        return DeploymentHistoryEntry(
            id=UUID(row[0]) if isinstance(row[0], str) else row[0],
            deployment_id=UUID(row[1]) if isinstance(row[1], str) else row[1],
            version=row[2],
            deployment_intent=row[3] if isinstance(row[3], dict) else {},
            terraform_state_key=row[4],
            commit_sha=row[5],
            created_at=row[6],
            expires_at=row[7],
        )

    async def get_version_summaries(self, deployment_id: str) -> list[HistoryVersionSummary]:
        """Get summary of all versions for API response.

        Args:
            deployment_id: Deployment UUID

        Returns:
            List of version summaries
        """
        history = await self.get_history(deployment_id)
        return [
            HistoryVersionSummary(
                version=entry.version,
                created_at=entry.created_at,
                commit_sha=entry.commit_sha,
            )
            for entry in history
        ]

    async def cleanup_expired_history(self) -> int:
        """Delete history entries that have expired.

        Returns:
            Number of deleted entries
        """
        result = await self._db.execute(
            text("""
                DELETE FROM deployment_history
                WHERE expires_at < NOW()
            """)
        )
        await self._db.commit()

        return result.rowcount

    async def delete_deployment_history(self, deployment_id: str) -> int:
        """Delete all history for a deployment (on teardown).

        Args:
            deployment_id: Deployment UUID

        Returns:
            Number of deleted entries
        """
        result = await self._db.execute(
            text("""
                DELETE FROM deployment_history
                WHERE deployment_id = :deployment_id
            """),
            {"deployment_id": deployment_id},
        )
        await self._db.commit()

        return result.rowcount


# Factory function for creating service with database session
def get_history_service(db: AsyncSession) -> HistoryService:
    """Create a HistoryService instance with the given database session.

    Args:
        db: Async database session

    Returns:
        HistoryService instance
    """
    return HistoryService(db)
