"""
Repository service for database operations.

Provides repository persistence with sync logic from GitHub.
"""

import logging
from typing import Any
from uuid import UUID

from src.config.database import get_db
from src.models.repository import Repository

logger = logging.getLogger(__name__)

# SQL column list for repository queries (keeps queries consistent)
_REPO_COLUMNS = """id, user_id, github_repo_id, github_full_name, default_branch,
                   project_type, detected_env_vars, last_analyzed_at,
                   created_at, updated_at"""


class RepositoryService:
    """Service for repository database operations."""

    async def sync_repositories(
        self,
        user_id: UUID,
        repos_from_github: list[dict[str, Any]],
    ) -> int:
        """Bulk upsert repositories from GitHub.

        Uses batch insert with ON CONFLICT for efficiency.

        Args:
            user_id: Database UUID of the user
            repos_from_github: List of repository dicts from GitHub API

        Returns:
            Count of synced repositories
        """
        if not repos_from_github:
            return 0

        async with get_db() as conn:
            # Prepare batch data
            values = [
                (
                    user_id,
                    repo["id"],  # github_repo_id
                    repo["full_name"],  # github_full_name
                    repo.get("default_branch", "main"),
                )
                for repo in repos_from_github
            ]

            # Batch upsert using UNNEST for better performance
            await conn.execute(
                """
                INSERT INTO repositories (user_id, github_repo_id, github_full_name, default_branch)
                SELECT * FROM UNNEST($1::uuid[], $2::bigint[], $3::text[], $4::text[])
                ON CONFLICT (user_id, github_repo_id) DO UPDATE SET
                    github_full_name = EXCLUDED.github_full_name,
                    default_branch = EXCLUDED.default_branch,
                    updated_at = NOW()
                """,
                [v[0] for v in values],  # user_ids
                [v[1] for v in values],  # github_repo_ids
                [v[2] for v in values],  # github_full_names
                [v[3] for v in values],  # default_branches
            )
            logger.info(f"Synced {len(values)} repositories for user {user_id}")
            return len(values)

    async def get_user_repositories(
        self,
        user_id: UUID,
        page: int = 1,
        per_page: int = 30,
    ) -> tuple[list[Repository], int]:
        """Get paginated repositories from database.

        Args:
            user_id: Database UUID of the user
            page: Page number (1-indexed)
            per_page: Items per page

        Returns:
            Tuple of (list of Repository models, total count)
        """
        async with get_db() as conn:
            offset = (page - 1) * per_page

            # Get total count
            total = await conn.fetchval(
                "SELECT COUNT(*) FROM repositories WHERE user_id = $1",
                user_id,
            )

            # Get paginated results
            rows = await conn.fetch(
                f"""
                SELECT {_REPO_COLUMNS}
                FROM repositories
                WHERE user_id = $1
                ORDER BY github_full_name ASC
                LIMIT $2 OFFSET $3
                """,
                user_id,
                per_page,
                offset,
            )

            repos = [Repository.model_validate(dict(row)) for row in rows]
            return repos, total or 0

    async def has_repositories(self, user_id: UUID) -> bool:
        """Check if user has any synced repositories.

        Args:
            user_id: Database UUID of the user

        Returns:
            True if user has at least one repository
        """
        async with get_db() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM repositories WHERE user_id = $1",
                user_id,
            )
            return (count or 0) > 0

    async def get_by_github_full_name(
        self,
        user_id: UUID,
        github_full_name: str,
    ) -> Repository | None:
        """Get repository by GitHub full name.

        Args:
            user_id: Database UUID of the user
            github_full_name: Full name in format 'owner/repo'

        Returns:
            Repository model if found, None otherwise
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                SELECT {_REPO_COLUMNS}
                FROM repositories
                WHERE user_id = $1 AND github_full_name = $2
                """,
                user_id,
                github_full_name,
            )
            return Repository.model_validate(dict(row)) if row else None


# Singleton instance
repository_service = RepositoryService()
