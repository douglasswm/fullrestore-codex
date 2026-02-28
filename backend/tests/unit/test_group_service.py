"""
Unit tests for group service.
T098 [US2] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest


class TestGroupServiceCreation:
    """Test repository group creation."""

    @pytest.mark.asyncio
    async def test_create_group_with_name(self) -> None:
        """Should create a group with just a name."""
        from src.services.group_service import GroupService

        service = GroupService()

        with patch.object(service, "_save_group", new_callable=AsyncMock) as mock_save:
            mock_save.return_value = MagicMock(
                id=uuid4(),
                name="Frontend Apps",
                user_id=uuid4(),
                repository_count=0,
            )

            group = await service.create_group(
                user_id="user-123",
                name="Frontend Apps",
            )

            assert group.name == "Frontend Apps"
            assert group.repository_count == 0
            mock_save.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_group_with_initial_repos(self) -> None:
        """Should create a group with initial repository members."""
        from src.services.group_service import GroupService

        service = GroupService()

        repo_ids = [uuid4(), uuid4(), uuid4()]

        with patch.object(service, "_save_group", new_callable=AsyncMock) as mock_save:
            mock_save.return_value = MagicMock(
                id=uuid4(),
                name="API Services",
                user_id=uuid4(),
                repository_count=3,
            )

            group = await service.create_group(
                user_id="user-123",
                name="API Services",
                repository_ids=repo_ids,
            )

            assert group.name == "API Services"
            assert group.repository_count == 3

    @pytest.mark.asyncio
    async def test_create_group_name_validation(self) -> None:
        """Should validate group name is not empty."""
        from src.services.group_service import GroupService

        service = GroupService()

        with pytest.raises(ValueError, match="name.*empty|required"):
            await service.create_group(
                user_id="user-123",
                name="",
            )

    @pytest.mark.asyncio
    async def test_create_group_unique_name_per_user(self) -> None:
        """Should enforce unique group names per user."""
        from src.services.group_service import GroupService

        service = GroupService()

        with patch.object(service, "_get_group_by_name", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = MagicMock(id=uuid4(), name="Existing Group")

            with pytest.raises(ValueError, match="already exists|duplicate"):
                await service.create_group(
                    user_id="user-123",
                    name="Existing Group",
                )


class TestGroupServiceRetrieval:
    """Test repository group retrieval."""

    @pytest.mark.asyncio
    async def test_list_groups_for_user(self) -> None:
        """Should list all groups for a user."""
        from src.services.group_service import GroupService

        service = GroupService()

        with patch.object(service, "_list_groups", new_callable=AsyncMock) as mock_list:
            mock_list.return_value = [
                MagicMock(id=uuid4(), name="Frontend", repository_count=3),
                MagicMock(id=uuid4(), name="Backend", repository_count=5),
            ]

            groups = await service.list_groups(user_id="user-123")

            assert len(groups) == 2
            assert groups[0].name == "Frontend"
            assert groups[1].name == "Backend"

    @pytest.mark.asyncio
    async def test_get_group_by_id(self) -> None:
        """Should retrieve a specific group by ID."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()

        with patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = MagicMock(
                id=group_id,
                name="My Group",
                repository_count=2,
            )

            group = await service.get_group(
                user_id="user-123",
                group_id=str(group_id),
            )

            assert group.id == group_id
            assert group.name == "My Group"

    @pytest.mark.asyncio
    async def test_get_group_not_found(self) -> None:
        """Should raise error when group not found."""
        from src.exceptions import NotFoundError
        from src.services.group_service import GroupService

        service = GroupService()

        with patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = None

            with pytest.raises(NotFoundError):
                await service.get_group(
                    user_id="user-123",
                    group_id=str(uuid4()),
                )

    @pytest.mark.asyncio
    async def test_get_group_with_members(self) -> None:
        """Should retrieve group with its member repository IDs."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()
        repo_ids = [uuid4(), uuid4()]

        with patch.object(service, "_get_group_with_members", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = MagicMock(
                id=group_id,
                name="My Group",
                repository_ids=repo_ids,
                repository_count=2,
            )

            group = await service.get_group_with_members(
                user_id="user-123",
                group_id=str(group_id),
            )

            assert len(group.repository_ids) == 2
            assert repo_ids[0] in group.repository_ids


class TestGroupServiceUpdate:
    """Test repository group updates."""

    @pytest.mark.asyncio
    async def test_update_group_name(self) -> None:
        """Should update group name."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()

        with (
            patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get,
            patch.object(service, "_update_group", new_callable=AsyncMock) as mock_update,
        ):
            mock_get.return_value = MagicMock(id=group_id, name="Old Name")
            mock_update.return_value = MagicMock(id=group_id, name="New Name")

            group = await service.update_group(
                user_id="user-123",
                group_id=str(group_id),
                name="New Name",
            )

            assert group.name == "New Name"

    @pytest.mark.asyncio
    async def test_add_repository_to_group(self) -> None:
        """Should add a repository to an existing group."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()
        repo_id = uuid4()

        with (
            patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get,
            patch.object(service, "_add_member", new_callable=AsyncMock) as mock_add,
        ):
            mock_get.return_value = MagicMock(id=group_id, repository_count=2)
            mock_add.return_value = MagicMock(id=group_id, repository_count=3)

            group = await service.add_repository(
                user_id="user-123",
                group_id=str(group_id),
                repository_id=str(repo_id),
            )

            assert group.repository_count == 3
            mock_add.assert_called_once()

    @pytest.mark.asyncio
    async def test_remove_repository_from_group(self) -> None:
        """Should remove a repository from a group."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()
        repo_id = uuid4()

        with (
            patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get,
            patch.object(service, "_remove_member", new_callable=AsyncMock) as mock_remove,
        ):
            mock_get.return_value = MagicMock(id=group_id, repository_count=3)
            mock_remove.return_value = MagicMock(id=group_id, repository_count=2)

            group = await service.remove_repository(
                user_id="user-123",
                group_id=str(group_id),
                repository_id=str(repo_id),
            )

            assert group.repository_count == 2
            mock_remove.assert_called_once()

    @pytest.mark.asyncio
    async def test_replace_all_members(self) -> None:
        """Should replace all group members with new list."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()
        new_repo_ids = [uuid4(), uuid4()]

        with (
            patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get,
            patch.object(service, "_replace_members", new_callable=AsyncMock) as mock_replace,
        ):
            mock_get.return_value = MagicMock(id=group_id, repository_count=5)
            mock_replace.return_value = MagicMock(id=group_id, repository_count=2)

            group = await service.update_group(
                user_id="user-123",
                group_id=str(group_id),
                repository_ids=new_repo_ids,
            )

            assert group.repository_count == 2


class TestGroupServiceDeletion:
    """Test repository group deletion."""

    @pytest.mark.asyncio
    async def test_delete_group(self) -> None:
        """Should delete a group."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()

        with (
            patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get,
            patch.object(service, "_delete_group", new_callable=AsyncMock) as mock_delete,
        ):
            mock_get.return_value = MagicMock(id=group_id)

            await service.delete_group(
                user_id="user-123",
                group_id=str(group_id),
            )

            mock_delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_group_not_found(self) -> None:
        """Should raise error when deleting non-existent group."""
        from src.exceptions import NotFoundError
        from src.services.group_service import GroupService

        service = GroupService()

        with patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = None

            with pytest.raises(NotFoundError):
                await service.delete_group(
                    user_id="user-123",
                    group_id=str(uuid4()),
                )


class TestGroupServiceAuthorization:
    """Test authorization for group operations."""

    @pytest.mark.asyncio
    async def test_cannot_access_other_user_group(self) -> None:
        """Should not allow accessing another user's group."""
        from src.exceptions import NotFoundError
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()
        other_user_id = uuid4()

        with patch.object(service, "_get_group", new_callable=AsyncMock) as mock_get:
            # Group exists but belongs to different user
            mock_get.return_value = MagicMock(
                id=group_id,
                user_id=other_user_id,  # Different user
            )

            with pytest.raises(NotFoundError):
                await service.get_group(
                    user_id="user-123",
                    group_id=str(group_id),
                )


class TestGroupServiceBatchOperations:
    """Test batch operations on groups."""

    @pytest.mark.asyncio
    async def test_get_deployable_repos_from_group(self) -> None:
        """Should get all repository URLs from a group for batch deployment."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()

        with patch.object(service, "_get_group_repositories", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = [
                MagicMock(id=uuid4(), full_name="user/repo1"),
                MagicMock(id=uuid4(), full_name="user/repo2"),
                MagicMock(id=uuid4(), full_name="user/repo3"),
            ]

            repos = await service.get_group_repositories(
                user_id="user-123",
                group_id=str(group_id),
            )

            assert len(repos) == 3
            assert repos[0].full_name == "user/repo1"

    @pytest.mark.asyncio
    async def test_deploy_group(self) -> None:
        """Should create batch deployment for all repos in a group."""
        from src.services.group_service import GroupService

        service = GroupService()
        group_id = uuid4()

        with (
            patch.object(service, "get_group_repositories", new_callable=AsyncMock) as mock_repos,
            patch("src.services.group_service.execution_service") as mock_exec,
        ):
            mock_repos.return_value = [
                MagicMock(id=uuid4(), full_name="user/repo1"),
                MagicMock(id=uuid4(), full_name="user/repo2"),
            ]
            mock_exec.batch_deploy = AsyncMock(
                return_value=MagicMock(
                    deployment_ids=[uuid4(), uuid4()],
                    failed=[],
                )
            )

            result = await service.deploy_group(
                user_id="user-123",
                group_id=str(group_id),
                provider="digitalocean",
                provider_credentials={"do_token": "test"},
                access_token="gho_test",
            )

            assert len(result.deployment_ids) == 2
            mock_exec.batch_deploy.assert_called_once()
