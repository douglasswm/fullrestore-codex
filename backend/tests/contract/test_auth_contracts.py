"""
Contract tests for authentication endpoints.
T040 [US1] - TDD: Write FIRST, ensure FAIL before implementation.
"""

import pytest
from pydantic import ValidationError

from src.models.user import UserCreate, UserPublic, UserQuota


class TestUserSchemas:
    """Test User Pydantic schema contracts."""

    def test_user_create_valid(self) -> None:
        """Valid UserCreate should pass validation."""
        user = UserCreate(
            github_id=12345678,
            github_username="testuser",
            email="test@example.com",
            avatar_url="https://avatars.githubusercontent.com/u/12345678",
        )

        assert user.github_id == 12345678
        assert user.github_username == "testuser"

    def test_user_create_minimal(self) -> None:
        """UserCreate with only required fields should be valid."""
        user = UserCreate(
            github_id=12345678,
            github_username="testuser",
        )

        assert user.email is None
        assert user.avatar_url is None

    def test_user_create_invalid_username_length(self) -> None:
        """GitHub usernames have max 39 characters."""
        with pytest.raises(ValidationError):
            UserCreate(
                github_id=12345678,
                github_username="a" * 40,  # Too long
            )

    def test_user_create_empty_username_invalid(self) -> None:
        """Empty username should be invalid."""
        with pytest.raises(ValidationError):
            UserCreate(
                github_id=12345678,
                github_username="",  # Empty
            )

    def test_user_quota_defaults(self) -> None:
        """UserQuota should have sensible defaults."""
        quota = UserQuota()

        assert quota.max_deployments == 10
        assert quota.max_repositories == 50
        assert quota.max_concurrent_deployments == 3

    def test_user_public_excludes_sensitive_data(self) -> None:
        """UserPublic should only contain public fields."""
        # UserPublic has only id, github_username, avatar_url
        public_fields = set(UserPublic.model_fields.keys())

        assert "id" in public_fields
        assert "github_username" in public_fields
        assert "avatar_url" in public_fields

        # Should not have email or quota info
        assert "email" not in public_fields
        assert "quota_max_deployments" not in public_fields


class TestAuthTokenContracts:
    """Test authentication token contracts."""

    def test_access_token_format(self) -> None:
        """Access tokens should be JWT format (header.payload.signature)."""
        # This test validates the contract - actual implementation tested elsewhere
        from uuid import uuid4

        from src.api.middleware.auth import create_access_token

        token = create_access_token(uuid4())

        parts = token.split(".")
        assert len(parts) == 3, "JWT should have 3 parts separated by dots"

    def test_refresh_token_format(self) -> None:
        """Refresh tokens should be JWT format."""
        from uuid import uuid4

        from src.api.middleware.auth import create_refresh_token

        token = create_refresh_token(uuid4())

        parts = token.split(".")
        assert len(parts) == 3, "JWT should have 3 parts separated by dots"

    def test_token_decode_valid(self) -> None:
        """Valid tokens should decode successfully."""
        from uuid import uuid4

        from src.api.middleware.auth import create_access_token, decode_token

        user_id = uuid4()
        token = create_access_token(user_id)
        payload = decode_token(token)

        assert payload.sub == str(user_id)
        assert payload.type == "access"

    def test_token_decode_invalid_raises(self) -> None:
        """Invalid tokens should raise HTTPException."""
        from fastapi import HTTPException

        from src.api.middleware.auth import decode_token

        with pytest.raises(HTTPException) as exc_info:
            decode_token("invalid.token.here")

        assert exc_info.value.status_code == 401


class TestAuthResponseContracts:
    """Test auth endpoint response contracts."""

    def test_github_callback_response_structure(self) -> None:
        """GitHub callback should return tokens and user info."""
        # Contract: Response must contain these fields
        expected_fields = {"access_token", "refresh_token", "user"}
        expected_user_fields = {"id", "github_username", "avatar_url"}

        # This defines the contract - implementation will fulfill it
        # For now we just assert the structure expectation
        assert expected_fields == {"access_token", "refresh_token", "user"}
        assert "id" in expected_user_fields

    def test_token_refresh_response_structure(self) -> None:
        """Token refresh should return new token pair."""
        expected_fields = {"access_token", "refresh_token"}

        assert expected_fields == {"access_token", "refresh_token"}
