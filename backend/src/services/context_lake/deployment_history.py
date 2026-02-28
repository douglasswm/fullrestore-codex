"""Deployment history provider for Context Lake.

Provides historical deployment context to help the AI learn from
past successful deployments and avoid repeating failures.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .base import DeploymentHistoryEntry

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from src.services.history_service import HistoryService


class DeploymentHistoryProvider:
    """Provides deployment history context for the Context Lake.

    Fetches historical deployment records to help the Terraform
    Generation Agent learn from past successes and failures.

    The history includes:
    - What provider/region combinations worked
    - Terraform configurations that succeeded
    - Recent deployment patterns

    Usage:
        provider = DeploymentHistoryProvider(history_service)
        history = await provider.get_history(user_id, "digitalocean")
    """

    # Default number of days to look back
    DEFAULT_LOOKBACK_DAYS = 90

    # Maximum history entries to return
    DEFAULT_LIMIT = 20

    def __init__(
        self,
        history_service: HistoryService | None = None,
        db_session: AsyncSession | None = None,
    ) -> None:
        """Initialize with HistoryService or direct database session.

        Args:
            history_service: Optional HistoryService instance
            db_session: Optional direct database session (fallback)
        """
        self.history_service = history_service
        self.db_session = db_session

    async def get_history(
        self,
        user_id: str,
        provider: str | None = None,
        limit: int = DEFAULT_LIMIT,
        lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    ) -> list[DeploymentHistoryEntry]:
        """Get deployment history for a user.

        Fetches recent deployment records, optionally filtered by provider.

        Args:
            user_id: User ID to fetch history for
            provider: Optional provider filter (e.g., "digitalocean")
            limit: Maximum number of entries to return
            lookback_days: Number of days to look back

        Returns:
            List of DeploymentHistoryEntry sorted by date (newest first)
        """
        since = datetime.now(UTC) - timedelta(days=lookback_days)

        # Try using HistoryService if available
        if self.history_service:
            return await self._get_via_history_service(user_id, provider, limit, since)

        # Fall back to direct database query
        if self.db_session:
            return await self._get_via_database(user_id, provider, limit, since)

        # No data source available
        return []

    async def _get_via_history_service(
        self,
        user_id: str,
        provider: str | None,
        limit: int,
        since: datetime,
    ) -> list[DeploymentHistoryEntry]:
        """Fetch history using the HistoryService.

        Args:
            user_id: User ID to fetch history for
            provider: Optional provider filter
            limit: Maximum entries
            since: Earliest date to include

        Returns:
            List of DeploymentHistoryEntry
        """
        # Note: The current HistoryService works per-deployment, not per-user
        # This is a placeholder for the proper implementation
        # In practice, we'd need to extend HistoryService or use direct DB
        return []

    async def _get_via_database(
        self,
        user_id: str,
        provider: str | None,
        limit: int,
        since: datetime,
    ) -> list[DeploymentHistoryEntry]:
        """Fetch history directly from the database.

        Queries the deployments table for recent user deployments.

        Args:
            user_id: User ID to fetch history for
            provider: Optional provider filter
            limit: Maximum entries
            since: Earliest date to include

        Returns:
            List of DeploymentHistoryEntry
        """
        if not self.db_session:
            return []

        # Build query
        query = """
            SELECT
                d.id as deployment_id,
                d.provider,
                d.intent->>'project_type' as project_type,
                d.terraform_config,
                d.status,
                d.created_at
            FROM deployments d
            WHERE d.user_id = :user_id
            AND d.created_at >= :since
        """

        params: dict[str, Any] = {
            "user_id": user_id,
            "since": since,
        }

        if provider:
            query += " AND d.provider = :provider"
            params["provider"] = provider

        query += " ORDER BY d.created_at DESC LIMIT :limit"
        params["limit"] = limit

        result = await self.db_session.execute(text(query), params)
        rows = result.fetchall()

        entries = []
        for row in rows:
            entries.append(
                DeploymentHistoryEntry(
                    deployment_id=str(row[0]),
                    provider=row[1] or "unknown",
                    project_type=row[2] or "unknown",
                    terraform_config=row[3] if isinstance(row[3], dict) else {},
                    success=row[4] == "succeeded",
                    created_at=row[5],
                )
            )

        return entries

    async def get_successful_patterns(
        self,
        user_id: str,
        provider: str,
        project_type: str | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Get Terraform configs from successful deployments.

        Extracts configuration patterns from past successes to help
        the AI generate similar configurations.

        Args:
            user_id: User ID
            provider: Cloud provider
            project_type: Optional project type filter
            limit: Maximum patterns to return

        Returns:
            List of Terraform configuration dicts
        """
        history = await self.get_history(user_id, provider)

        # Filter to successful deployments
        successful = [h for h in history if h.success]

        # Optionally filter by project type
        if project_type:
            successful = [h for h in successful if h.project_type == project_type]

        # Extract Terraform configs
        patterns = [h.terraform_config for h in successful[:limit]]

        return patterns
