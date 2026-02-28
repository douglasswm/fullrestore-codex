"""
Unit tests for repository service.
Tests repository persistence with sync logic from GitHub.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest


class TestRepositoryServiceSync:
    """Test repository sync operations."""

    @pytest.mark.asyncio
    async def test_sync_repositories_batch_insert(self):
        """Sync performs batch upsert with UNNEST."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")
        repos_from_github = [
            {"id": 1001, "full_name": "user/repo1", "default_branch": "main"},
            {"id": 1002, "full_name": "user/repo2", "default_branch": "develop"},
            {"id": 1003, "full_name": "user/repo3", "default_branch": "main"},
        ]

        mock_conn = AsyncMock()
        mock_conn.execute = AsyncMock(return_value="INSERT 0 3")

        with patch("src.services.repository_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.repository_service import RepositoryService

            service = RepositoryService()
            result = await service.sync_repositories(user_id, repos_from_github)

            assert result == 3
            mock_conn.execute.assert_called_once()
            # Verify SQL uses UNNEST for batch insert
            call_args = mock_conn.execute.call_args
            assert "UNNEST" in call_args[0][0]
            assert "ON CONFLICT" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_sync_repositories_empty_list(self):
        """Sync with empty list returns 0 and doesn't call DB."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")

        with patch("src.services.repository_service.get_db") as mock_get_db:
            # Should not even create a connection
            from src.services.repository_service import RepositoryService

            service = RepositoryService()
            result = await service.sync_repositories(user_id, [])

            assert result == 0
            mock_get_db.assert_not_called()


class TestRepositoryServiceGetUserRepositories:
    """Test paginated repository retrieval."""

    @pytest.mark.asyncio
    async def test_get_user_repositories_pagination(self):
        """Get repositories with correct offset/limit."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")
        mock_rows = [
            {
                "id": UUID("aaaaaaaa-1234-5678-1234-567812345678"),
                "user_id": user_id,
                "github_repo_id": 1001,
                "github_full_name": "user/repo1",
                "default_branch": "main",
                "project_type": None,
                "detected_env_vars": None,
                "last_analyzed_at": None,
                "created_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            },
            {
                "id": UUID("bbbbbbbb-1234-5678-1234-567812345678"),
                "user_id": user_id,
                "github_repo_id": 1002,
                "github_full_name": "user/repo2",
                "default_branch": "develop",
                "project_type": None,
                "detected_env_vars": None,
                "last_analyzed_at": None,
                "created_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            },
        ]

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value=5)  # Total count
        mock_conn.fetch = AsyncMock(return_value=mock_rows)

        with patch("src.services.repository_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.repository_service import RepositoryService

            service = RepositoryService()
            repos, total = await service.get_user_repositories(user_id, page=2, per_page=2)

            assert total == 5
            assert len(repos) == 2
            assert repos[0].github_full_name == "user/repo1"
            assert repos[1].github_full_name == "user/repo2"

            # Verify offset calculation: page 2 with per_page 2 = offset 2
            fetch_call = mock_conn.fetch.call_args
            assert fetch_call[0][2] == 2  # per_page (LIMIT)
            assert fetch_call[0][3] == 2  # offset (page 2 - 1) * 2


class TestRepositoryServiceHasRepositories:
    """Test has_repositories check."""

    @pytest.mark.asyncio
    async def test_has_repositories_true(self):
        """Returns True when count > 0."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value=5)

        with patch("src.services.repository_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.repository_service import RepositoryService

            service = RepositoryService()
            result = await service.has_repositories(user_id)

            assert result is True

    @pytest.mark.asyncio
    async def test_has_repositories_false(self):
        """Returns False when count = 0."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value=0)

        with patch("src.services.repository_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.repository_service import RepositoryService

            service = RepositoryService()
            result = await service.has_repositories(user_id)

            assert result is False

    @pytest.mark.asyncio
    async def test_has_repositories_none_value(self):
        """Returns False when fetchval returns None."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value=None)

        with patch("src.services.repository_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.repository_service import RepositoryService

            service = RepositoryService()
            result = await service.has_repositories(user_id)

            assert result is False


class TestRepositoryServiceGetByFullName:
    """Test lookup by GitHub full name."""

    @pytest.mark.asyncio
    async def test_get_by_github_full_name_found(self):
        """Returns Repository when found."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")
        mock_row = {
            "id": UUID("aaaaaaaa-1234-5678-1234-567812345678"),
            "user_id": user_id,
            "github_repo_id": 1001,
            "github_full_name": "user/repo1",
            "default_branch": "main",
            "project_type": None,
            "detected_env_vars": None,
            "last_analyzed_at": None,
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=mock_row)

        with patch("src.services.repository_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.repository_service import RepositoryService

            service = RepositoryService()
            result = await service.get_by_github_full_name(user_id, "user/repo1")

            assert result is not None
            assert result.github_full_name == "user/repo1"

    @pytest.mark.asyncio
    async def test_get_by_github_full_name_not_found(self):
        """Returns None when not found."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=None)

        with patch("src.services.repository_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.repository_service import RepositoryService

            service = RepositoryService()
            result = await service.get_by_github_full_name(user_id, "nonexistent/repo")

            assert result is None
