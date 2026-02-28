"""
Repository group management service.
T105 [US2] - Create, update, delete repository groups.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel

from src.exceptions import NotFoundError
from src.models.repository_group import (
    RepositoryGroup,
    RepositoryGroupWithMembers,
)


class GroupRecord(BaseModel):
    """Internal record for repository groups."""

    id: UUID
    user_id: UUID
    name: str
    repository_ids: list[UUID]
    created_at: datetime


class RepositoryInfo(BaseModel):
    """Repository info for group operations."""

    id: UUID
    full_name: str


class GroupService:
    """Service for managing repository groups."""

    # In-memory storage (in production, use PostgreSQL)
    _groups: dict[str, GroupRecord] = {}

    async def create_group(
        self,
        user_id: str,
        name: str,
        repository_ids: list[UUID] | None = None,
    ) -> RepositoryGroup:
        """Create a new repository group.

        Args:
            user_id: User ID
            name: Group name
            repository_ids: Optional initial repository members

        Returns:
            Created group

        Raises:
            ValueError: If name is empty or group already exists
        """
        if not name or not name.strip():
            raise ValueError("Group name cannot be empty")

        # Check for duplicate name
        existing = await self._get_group_by_name(user_id, name)
        if existing:
            raise ValueError(f"Group '{name}' already exists")

        now = datetime.now(UTC)
        repo_ids = repository_ids or []

        record = GroupRecord(
            id=uuid4(),
            user_id=UUID(user_id) if isinstance(user_id, str) else user_id,
            name=name.strip(),
            repository_ids=repo_ids,
            created_at=now,
        )

        await self._save_group(record)

        return RepositoryGroup(
            id=record.id,
            user_id=record.user_id,
            name=record.name,
            repository_count=len(record.repository_ids),
            created_at=record.created_at,
        )

    async def list_groups(self, user_id: str) -> list[RepositoryGroup]:
        """List all groups for a user.

        Args:
            user_id: User ID

        Returns:
            List of groups
        """
        groups = await self._list_groups(user_id)
        return [
            RepositoryGroup(
                id=g.id,
                user_id=g.user_id,
                name=g.name,
                repository_count=len(g.repository_ids),
                created_at=g.created_at,
            )
            for g in groups
        ]

    async def get_group(
        self,
        user_id: str,
        group_id: str,
    ) -> RepositoryGroup:
        """Get a specific group.

        Args:
            user_id: User ID
            group_id: Group ID

        Returns:
            Group

        Raises:
            NotFoundError: If group not found
        """
        record = await self._get_group(group_id)

        if not record or str(record.user_id) != user_id:
            raise NotFoundError("Group", group_id)

        return RepositoryGroup(
            id=record.id,
            user_id=record.user_id,
            name=record.name,
            repository_count=len(record.repository_ids),
            created_at=record.created_at,
        )

    async def get_group_with_members(
        self,
        user_id: str,
        group_id: str,
    ) -> RepositoryGroupWithMembers:
        """Get a group with its member repository IDs.

        Args:
            user_id: User ID
            group_id: Group ID

        Returns:
            Group with members

        Raises:
            NotFoundError: If group not found
        """
        record = await self._get_group_with_members(group_id)

        if not record or str(record.user_id) != user_id:
            raise NotFoundError("Group", group_id)

        return RepositoryGroupWithMembers(
            id=record.id,
            user_id=record.user_id,
            name=record.name,
            repository_count=len(record.repository_ids),
            repository_ids=record.repository_ids,
            created_at=record.created_at,
        )

    async def update_group(
        self,
        user_id: str,
        group_id: str,
        name: str | None = None,
        repository_ids: list[UUID] | None = None,
    ) -> RepositoryGroup:
        """Update a group's name and/or members.

        Args:
            user_id: User ID
            group_id: Group ID
            name: New name (optional)
            repository_ids: Replace all members (optional)

        Returns:
            Updated group

        Raises:
            NotFoundError: If group not found
        """
        record = await self._get_group(group_id)

        if not record or str(record.user_id) != user_id:
            raise NotFoundError("Group", group_id)

        if name is not None:
            if not name.strip():
                raise ValueError("Group name cannot be empty")
            record.name = name.strip()

        if repository_ids is not None:
            record.repository_ids = repository_ids
            await self._replace_members(record)

        await self._update_group(record)

        return RepositoryGroup(
            id=record.id,
            user_id=record.user_id,
            name=record.name,
            repository_count=len(record.repository_ids),
            created_at=record.created_at,
        )

    async def add_repository(
        self,
        user_id: str,
        group_id: str,
        repository_id: str,
    ) -> RepositoryGroup:
        """Add a repository to a group.

        Args:
            user_id: User ID
            group_id: Group ID
            repository_id: Repository ID to add

        Returns:
            Updated group

        Raises:
            NotFoundError: If group not found
        """
        record = await self._get_group(group_id)

        if not record or str(record.user_id) != user_id:
            raise NotFoundError("Group", group_id)

        repo_uuid = UUID(repository_id) if isinstance(repository_id, str) else repository_id

        if repo_uuid not in record.repository_ids:
            record.repository_ids.append(repo_uuid)
            await self._add_member(record, repo_uuid)

        return RepositoryGroup(
            id=record.id,
            user_id=record.user_id,
            name=record.name,
            repository_count=len(record.repository_ids),
            created_at=record.created_at,
        )

    async def remove_repository(
        self,
        user_id: str,
        group_id: str,
        repository_id: str,
    ) -> RepositoryGroup:
        """Remove a repository from a group.

        Args:
            user_id: User ID
            group_id: Group ID
            repository_id: Repository ID to remove

        Returns:
            Updated group

        Raises:
            NotFoundError: If group not found
        """
        record = await self._get_group(group_id)

        if not record or str(record.user_id) != user_id:
            raise NotFoundError("Group", group_id)

        repo_uuid = UUID(repository_id) if isinstance(repository_id, str) else repository_id

        if repo_uuid in record.repository_ids:
            record.repository_ids.remove(repo_uuid)
            await self._remove_member(record, repo_uuid)

        return RepositoryGroup(
            id=record.id,
            user_id=record.user_id,
            name=record.name,
            repository_count=len(record.repository_ids),
            created_at=record.created_at,
        )

    async def delete_group(
        self,
        user_id: str,
        group_id: str,
    ) -> None:
        """Delete a group.

        Args:
            user_id: User ID
            group_id: Group ID

        Raises:
            NotFoundError: If group not found
        """
        record = await self._get_group(group_id)

        if not record or str(record.user_id) != user_id:
            raise NotFoundError("Group", group_id)

        await self._delete_group(group_id)

    async def get_group_repositories(
        self,
        user_id: str,
        group_id: str,
    ) -> list[RepositoryInfo]:
        """Get repository info for all members of a group.

        Args:
            user_id: User ID
            group_id: Group ID

        Returns:
            List of repository info

        Raises:
            NotFoundError: If group not found
        """
        record = await self._get_group(group_id)

        if not record or str(record.user_id) != user_id:
            raise NotFoundError("Group", group_id)

        return await self._get_group_repositories(record)

    async def deploy_group(
        self,
        user_id: str,
        group_id: str,
        provider: str,
        provider_credentials: dict[str, str],
        access_token: str,
    ) -> Any:
        """Deploy all repositories in a group.

        Args:
            user_id: User ID
            group_id: Group ID
            provider: Target provider
            provider_credentials: Provider credentials
            access_token: GitHub access token

        Returns:
            Batch deployment result

        Raises:
            NotFoundError: If group not found
        """
        repos = await self.get_group_repositories(user_id, group_id)

        if not repos:
            raise ValueError("Group has no repositories")

        # Import here to avoid circular imports
        from src.models.deployment import DeploymentCreate
        from src.services.execution_service import execution_service

        deployments = [
            DeploymentCreate(
                repository_id=repo.id,
                provider=provider,
            )
            for repo in repos
        ]

        return await execution_service.batch_deploy(
            user_id=user_id,
            deployments=deployments,
            provider_credentials={provider: provider_credentials},
            access_token=access_token,
        )

    # ==========================================================================
    # Internal/Database methods (in production, these would query PostgreSQL)
    # ==========================================================================

    async def _save_group(self, record: GroupRecord) -> GroupRecord:
        """Save a group to storage."""
        self._groups[str(record.id)] = record
        return record

    async def _get_group(self, group_id: str) -> GroupRecord | None:
        """Get a group by ID."""
        return self._groups.get(group_id)

    async def _get_group_with_members(self, group_id: str) -> GroupRecord | None:
        """Get a group with members by ID."""
        return self._groups.get(group_id)

    async def _get_group_by_name(self, user_id: str, name: str) -> GroupRecord | None:
        """Get a group by name for a user."""
        for record in self._groups.values():
            if str(record.user_id) == user_id and record.name.lower() == name.lower():
                return record
        return None

    async def _list_groups(self, user_id: str) -> list[GroupRecord]:
        """List all groups for a user."""
        return [record for record in self._groups.values() if str(record.user_id) == user_id]

    async def _update_group(self, record: GroupRecord) -> GroupRecord:
        """Update a group in storage."""
        self._groups[str(record.id)] = record
        return record

    async def _delete_group(self, group_id: str) -> None:
        """Delete a group from storage."""
        if group_id in self._groups:
            del self._groups[group_id]

    async def _add_member(self, record: GroupRecord, repo_id: UUID) -> GroupRecord:
        """Add a member to a group."""
        # Already handled in the main method
        return record

    async def _remove_member(self, record: GroupRecord, repo_id: UUID) -> GroupRecord:
        """Remove a member from a group."""
        # Already handled in the main method
        return record

    async def _replace_members(self, record: GroupRecord) -> GroupRecord:
        """Replace all members of a group."""
        # Already handled in the main method
        return record

    async def _get_group_repositories(
        self,
        record: GroupRecord,
    ) -> list[RepositoryInfo]:
        """Get repository info for group members."""
        # In production, this would query the repositories table
        # For now, return mock data based on IDs
        return [
            RepositoryInfo(
                id=repo_id,
                full_name=f"user/repo-{str(repo_id)[:8]}",
            )
            for repo_id in record.repository_ids
        ]


# Singleton instance
group_service = GroupService()
