"""
User service for database operations.

Provides user persistence with upsert logic to handle OAuth login/re-login.
"""

import logging
from uuid import UUID

from src.config.database import get_db
from src.models.user import User

logger = logging.getLogger(__name__)

# SQL column list for user queries (keeps queries consistent)
_USER_COLUMNS = """id, github_id, github_username, email, avatar_url,
                   quota_max_deployments, quota_max_repositories,
                   quota_max_concurrent_deployments, created_at, updated_at"""


class UserService:
    """Service for user database operations."""

    async def upsert_user(
        self,
        github_id: int,
        github_username: str,
        email: str | None,
        avatar_url: str | None,
    ) -> User:
        """Create or update user, return User model with UUID.

        Uses ON CONFLICT to handle re-login gracefully.

        Args:
            github_id: GitHub user ID
            github_username: GitHub username
            email: User email (may be None)
            avatar_url: GitHub avatar URL (may be None)

        Returns:
            User model with database UUID
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                INSERT INTO users (github_id, github_username, email, avatar_url)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (github_id) DO UPDATE SET
                    github_username = EXCLUDED.github_username,
                    email = COALESCE(EXCLUDED.email, users.email),
                    avatar_url = COALESCE(EXCLUDED.avatar_url, users.avatar_url),
                    updated_at = NOW()
                RETURNING {_USER_COLUMNS}
                """,
                github_id,
                github_username,
                email,
                avatar_url,
            )
            logger.info(f"Upserted user: github_id={github_id}, db_id={row['id']}")
            return User.model_validate(dict(row))

    async def get_by_github_id(self, github_id: int) -> User | None:
        """Lookup user by GitHub ID (for resolving user_id from JWT).

        Args:
            github_id: GitHub user ID

        Returns:
            User model if found, None otherwise
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"SELECT {_USER_COLUMNS} FROM users WHERE github_id = $1",
                github_id,
            )
            return User.model_validate(dict(row)) if row else None

    async def get_by_id(self, user_id: UUID) -> User | None:
        """Lookup user by UUID.

        Args:
            user_id: Database UUID

        Returns:
            User model if found, None otherwise
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"SELECT {_USER_COLUMNS} FROM users WHERE id = $1",
                user_id,
            )
            return User.model_validate(dict(row)) if row else None

    async def update_github_app_installation_id(self, user_id: UUID, installation_id: int | None) -> None:
        """Update user's GitHub App installation ID.

        This is called during OAuth callback to proactively save the installation ID
        when we detect the user has the app installed. This ensures the ID is saved
        even if webhooks cannot reach the server (e.g., localhost development).

        The webhook handler also updates this field, providing redundancy.

        Args:
            user_id: Database UUID of the user
            installation_id: GitHub App installation ID, or None to clear
        """
        async with get_db() as conn:
            await conn.execute(
                """
                UPDATE users
                SET github_app_installation_id = $1, updated_at = NOW()
                WHERE id = $2
                """,
                installation_id,
                user_id,
            )
            logger.info(f"Updated github_app_installation_id for user {user_id}: {installation_id}")


# Singleton instance
user_service = UserService()
