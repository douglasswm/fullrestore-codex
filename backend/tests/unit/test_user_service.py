"""
Unit tests for user service.
Tests user persistence with upsert logic.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest


class TestUserServiceUpsert:
    """Test user upsert operations."""

    @pytest.mark.asyncio
    async def test_upsert_user_creates_new(self):
        """Upsert creates a new user when none exists."""
        mock_row = {
            "id": UUID("12345678-1234-5678-1234-567812345678"),
            "github_id": 12345,
            "github_username": "testuser",
            "email": "test@example.com",
            "avatar_url": "https://github.com/images/testuser.png",
            "quota_max_deployments": 10,
            "quota_max_repositories": 50,
            "quota_max_concurrent_deployments": 3,
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=mock_row)

        with patch("src.services.user_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.user_service import UserService

            service = UserService()
            result = await service.upsert_user(
                github_id=12345,
                github_username="testuser",
                email="test@example.com",
                avatar_url="https://github.com/images/testuser.png",
            )

            assert result.id == UUID("12345678-1234-5678-1234-567812345678")
            assert result.github_id == 12345
            assert result.github_username == "testuser"
            assert result.email == "test@example.com"
            mock_conn.fetchrow.assert_called_once()
            # Verify SQL contains ON CONFLICT
            call_args = mock_conn.fetchrow.call_args
            assert "ON CONFLICT" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_upsert_user_updates_existing(self):
        """Upsert updates an existing user on conflict."""
        mock_row = {
            "id": UUID("12345678-1234-5678-1234-567812345678"),
            "github_id": 12345,
            "github_username": "newusername",  # Updated
            "email": "test@example.com",
            "avatar_url": "https://github.com/images/newavatar.png",  # Updated
            "quota_max_deployments": 10,
            "quota_max_repositories": 50,
            "quota_max_concurrent_deployments": 3,
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=mock_row)

        with patch("src.services.user_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.user_service import UserService

            service = UserService()
            result = await service.upsert_user(
                github_id=12345,
                github_username="newusername",
                email="test@example.com",
                avatar_url="https://github.com/images/newavatar.png",
            )

            assert result.github_username == "newusername"
            assert str(result.avatar_url) == "https://github.com/images/newavatar.png"


class TestUserServiceGetByGithubId:
    """Test lookup by GitHub ID."""

    @pytest.mark.asyncio
    async def test_get_by_github_id_found(self):
        """Returns User when found."""
        mock_row = {
            "id": UUID("12345678-1234-5678-1234-567812345678"),
            "github_id": 12345,
            "github_username": "testuser",
            "email": "test@example.com",
            "avatar_url": "https://github.com/images/testuser.png",
            "quota_max_deployments": 10,
            "quota_max_repositories": 50,
            "quota_max_concurrent_deployments": 3,
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=mock_row)

        with patch("src.services.user_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.user_service import UserService

            service = UserService()
            result = await service.get_by_github_id(12345)

            assert result is not None
            assert result.github_id == 12345
            mock_conn.fetchrow.assert_called_once()
            call_args = mock_conn.fetchrow.call_args
            assert "github_id = $1" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_get_by_github_id_not_found(self):
        """Returns None when not found."""
        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=None)

        with patch("src.services.user_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.user_service import UserService

            service = UserService()
            result = await service.get_by_github_id(99999)

            assert result is None


class TestUserServiceGetById:
    """Test lookup by UUID."""

    @pytest.mark.asyncio
    async def test_get_by_id_found(self):
        """Returns User when found by UUID."""
        user_id = UUID("12345678-1234-5678-1234-567812345678")
        mock_row = {
            "id": user_id,
            "github_id": 12345,
            "github_username": "testuser",
            "email": "test@example.com",
            "avatar_url": "https://github.com/images/testuser.png",
            "quota_max_deployments": 10,
            "quota_max_repositories": 50,
            "quota_max_concurrent_deployments": 3,
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=mock_row)

        with patch("src.services.user_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.user_service import UserService

            service = UserService()
            result = await service.get_by_id(user_id)

            assert result is not None
            assert result.id == user_id
            mock_conn.fetchrow.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_by_id_not_found(self):
        """Returns None when not found by UUID."""
        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=None)

        with patch("src.services.user_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=None)

            from src.services.user_service import UserService

            service = UserService()
            result = await service.get_by_id(UUID("00000000-0000-0000-0000-000000000000"))

            assert result is None
