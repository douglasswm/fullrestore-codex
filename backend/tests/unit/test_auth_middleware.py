"""
Unit tests for auth middleware.
Cycle 3 Test Coverage - Security-critical token validation.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import jwt
import pytest
from fastapi import HTTPException

from src.api.middleware.auth import (
    AuthenticatedUser,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    get_current_user_optional,
    resolve_user_uuid,
)
from src.config.settings import get_settings


class TestTokenDecoding:
    """Test JWT token decoding."""

    @pytest.fixture
    def valid_access_token(self):
        """Create a valid access token."""
        settings = get_settings()
        payload = {
            "sub": "user-123",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "iat": datetime.now(UTC),
            "type": "access",
            "jti": "test-token-id-12345",  # Required for token validation
        }
        return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

    def test_decode_valid_token(self, valid_access_token):
        """Valid JWT returns TokenPayload."""
        result = decode_token(valid_access_token)

        assert result.sub == "user-123"
        assert result.type == "access"

    def test_decode_expired_token(self):
        """Expired JWT raises 401."""
        settings = get_settings()
        payload = {
            "sub": "user-123",
            "exp": datetime.now(UTC) - timedelta(hours=1),
            "iat": datetime.now(UTC) - timedelta(hours=2),
            "type": "access",
        }
        expired_token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

        with pytest.raises(HTTPException) as exc_info:
            decode_token(expired_token)

        assert exc_info.value.status_code == 401
        assert "Invalid token" in exc_info.value.detail

    def test_decode_invalid_signature(self):
        """Wrong secret raises 401."""
        payload = {
            "sub": "user-123",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "iat": datetime.now(UTC),
            "type": "access",
        }
        wrong_key_token = jwt.encode(payload, "wrong-secret-key", algorithm="HS256")

        with pytest.raises(HTTPException) as exc_info:
            decode_token(wrong_key_token)

        assert exc_info.value.status_code == 401
        assert "Invalid token" in exc_info.value.detail

    def test_decode_malformed_token(self):
        """Non-JWT string raises 401."""
        with pytest.raises(HTTPException) as exc_info:
            decode_token("not-a-valid-jwt")

        assert exc_info.value.status_code == 401
        assert "Invalid token" in exc_info.value.detail

    def test_decode_missing_claims(self):
        """Missing required claims raises 401 or validation error."""
        settings = get_settings()
        # Token missing 'sub' claim
        payload = {
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "iat": datetime.now(UTC),
            "type": "access",
        }
        incomplete_token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

        # Could raise HTTPException or pydantic ValidationError
        with pytest.raises((HTTPException, Exception)):
            decode_token(incomplete_token)


class TestGetCurrentUser:
    """Test get_current_user dependency."""

    @pytest.fixture
    def mock_credentials(self):
        """Create mock credentials object."""
        credentials = MagicMock()
        return credentials

    @pytest.mark.asyncio
    @patch("src.services.auth_service.auth_service")
    async def test_get_current_user_access_token(self, mock_auth_service, mock_credentials):
        """Access token returns AuthenticatedUser."""
        # Mock token blacklist check
        mock_auth_service.is_token_blacklisted = AsyncMock(return_value=False)

        settings = get_settings()
        payload = {
            "sub": "user-456",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "iat": datetime.now(UTC),
            "type": "access",
            "jti": "test-jti-456",
        }
        token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
        mock_credentials.credentials = token

        # Create mock request
        mock_request = MagicMock()
        mock_request.client = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_request.headers = {"user-agent": "test-agent"}

        result = await get_current_user(mock_request, mock_credentials)

        assert isinstance(result, AuthenticatedUser)
        assert result.user_id == "user-456"
        assert result.token_type == "access"

    @pytest.mark.asyncio
    @patch("src.services.auth_service.auth_service")
    async def test_get_current_user_refresh_token_rejected(self, mock_auth_service, mock_credentials):
        """Refresh token raises 401 'Invalid token type'."""
        # Mock token blacklist check (won't be reached but needed for setup)
        mock_auth_service.is_token_blacklisted = AsyncMock(return_value=False)

        settings = get_settings()
        payload = {
            "sub": "user-789",
            "exp": datetime.now(UTC) + timedelta(days=7),
            "iat": datetime.now(UTC),
            "type": "refresh",
            "jti": "test-jti-789",
        }
        token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
        mock_credentials.credentials = token

        # Create mock request
        mock_request = MagicMock()
        mock_request.client = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_request.headers = {"user-agent": "test-agent"}

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(mock_request, mock_credentials)

        assert exc_info.value.status_code == 401
        assert "Invalid token type" in exc_info.value.detail

    @pytest.mark.asyncio
    @patch("src.services.auth_service.auth_service")
    async def test_get_current_user_extracts_github_username(self, mock_auth_service, mock_credentials):
        """github_username extracted from payload."""
        # Mock token blacklist check
        mock_auth_service.is_token_blacklisted = AsyncMock(return_value=False)

        settings = get_settings()
        payload = {
            "sub": "user-101",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "iat": datetime.now(UTC),
            "type": "access",
            "jti": "test-jti-101",
            "github_username": "octocat",
        }
        token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
        mock_credentials.credentials = token

        # Create mock request
        mock_request = MagicMock()
        mock_request.client = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_request.headers = {"user-agent": "test-agent"}

        result = await get_current_user(mock_request, mock_credentials)

        assert result.github_username == "octocat"

    @pytest.mark.asyncio
    @patch("src.services.auth_service.auth_service")
    async def test_get_current_user_missing_github_username(self, mock_auth_service, mock_credentials):
        """Missing github_username is None."""
        # Mock token blacklist check
        mock_auth_service.is_token_blacklisted = AsyncMock(return_value=False)

        settings = get_settings()
        payload = {
            "sub": "user-102",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "iat": datetime.now(UTC),
            "type": "access",
            "jti": "test-jti-102",
        }
        token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
        mock_credentials.credentials = token

        # Create mock request
        mock_request = MagicMock()
        mock_request.client = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_request.headers = {"user-agent": "test-agent"}

        result = await get_current_user(mock_request, mock_credentials)

        assert result.github_username is None


class TestGetCurrentUserOptional:
    """Test get_current_user_optional dependency."""

    @pytest.mark.asyncio
    @patch("src.services.auth_service.auth_service")
    async def test_optional_with_valid_token(self, mock_auth_service):
        """Returns AuthenticatedUser with valid token."""
        # Mock token blacklist check
        mock_auth_service.is_token_blacklisted = AsyncMock(return_value=False)

        settings = get_settings()
        payload = {
            "sub": "user-201",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "iat": datetime.now(UTC),
            "type": "access",
            "jti": "test-jti-201",
        }
        token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

        credentials = MagicMock()
        credentials.credentials = token

        # Create mock request
        mock_request = MagicMock()
        mock_request.client = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_request.headers = {"user-agent": "test-agent"}

        result = await get_current_user_optional(mock_request, credentials)

        assert result is not None
        assert result.user_id == "user-201"

    @pytest.mark.asyncio
    async def test_optional_without_token(self):
        """Returns None without token."""
        # Create mock request
        mock_request = MagicMock()
        mock_request.client = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_request.headers = {"user-agent": "test-agent"}

        result = await get_current_user_optional(mock_request, None)

        assert result is None

    @pytest.mark.asyncio
    async def test_optional_with_invalid_token(self):
        """Returns None with invalid token (no exception)."""
        credentials = MagicMock()
        credentials.credentials = "invalid-token"

        # Create mock request
        mock_request = MagicMock()
        mock_request.client = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_request.headers = {"user-agent": "test-agent"}

        result = await get_current_user_optional(mock_request, credentials)

        assert result is None


class TestTokenCreation:
    """Test token creation functions."""

    def test_create_access_token(self):
        """Token has correct claims and expiry."""
        settings = get_settings()
        user_id = "user-301"

        token = create_access_token(user_id)

        # Decode and verify
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])

        assert payload["sub"] == user_id
        assert payload["type"] == "access"
        assert "exp" in payload
        assert "iat" in payload

        # Check expiry is approximately correct (within a few seconds)
        exp = datetime.fromtimestamp(payload["exp"], tz=UTC)
        expected_exp = datetime.now(UTC) + timedelta(minutes=settings.jwt_access_token_expire_minutes)
        assert abs((exp - expected_exp).total_seconds()) < 5

    def test_create_refresh_token(self):
        """Token has type=refresh and 7-day expiry."""
        settings = get_settings()
        user_id = "user-302"

        token = create_refresh_token(user_id)

        # Decode and verify
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])

        assert payload["sub"] == user_id
        assert payload["type"] == "refresh"

        # Check expiry is approximately 7 days
        exp = datetime.fromtimestamp(payload["exp"], tz=UTC)
        expected_exp = datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days)
        assert abs((exp - expected_exp).total_seconds()) < 5

    def test_access_token_includes_github_username(self):
        """Optional github_username included in token."""
        settings = get_settings()
        user_id = "user-303"
        github_username = "testuser"

        token = create_access_token(user_id, github_username=github_username)

        # Decode and verify
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])

        assert payload["github_username"] == github_username

    def test_access_token_without_github_username(self):
        """Token without github_username doesn't include it."""
        settings = get_settings()
        user_id = "user-304"

        token = create_access_token(user_id)

        # Decode and verify
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])

        assert "github_username" not in payload

    def test_create_access_token_with_uuid(self):
        """Token creation works with UUID user_id."""
        import uuid

        user_uuid = uuid.uuid4()

        token = create_access_token(user_uuid)

        settings = get_settings()
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])

        assert payload["sub"] == str(user_uuid)

    def test_create_refresh_token_with_uuid(self):
        """Refresh token creation works with UUID user_id."""
        import uuid

        user_uuid = uuid.uuid4()

        token = create_refresh_token(user_uuid)

        settings = get_settings()
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])

        assert payload["sub"] == str(user_uuid)


class TestResolveUserUuid:
    """Test resolve_user_uuid helper function."""

    @pytest.mark.asyncio
    async def test_resolve_user_uuid_legacy_format(self):
        """'user_12345' format resolves via github_id lookup."""
        mock_user = MagicMock()
        mock_user.id = UUID("12345678-1234-5678-1234-567812345678")

        with patch("src.services.user_service.user_service") as mock_service:
            mock_service.get_by_github_id = AsyncMock(return_value=mock_user)

            result = await resolve_user_uuid("user_12345")

            assert result == UUID("12345678-1234-5678-1234-567812345678")
            mock_service.get_by_github_id.assert_called_once_with(12345)

    @pytest.mark.asyncio
    async def test_resolve_user_uuid_legacy_format_not_found(self):
        """'user_12345' format returns None when user not found."""
        with patch("src.services.user_service.user_service") as mock_service:
            mock_service.get_by_github_id = AsyncMock(return_value=None)

            result = await resolve_user_uuid("user_99999")

            assert result is None

    @pytest.mark.asyncio
    async def test_resolve_user_uuid_uuid_format(self):
        """UUID string format returns UUID directly."""
        uuid_str = "12345678-1234-5678-1234-567812345678"

        result = await resolve_user_uuid(uuid_str)

        assert result == UUID(uuid_str)

    @pytest.mark.asyncio
    async def test_resolve_user_uuid_invalid_legacy_format(self):
        """Invalid 'user_xxx' format returns None."""
        result = await resolve_user_uuid("user_notanumber")

        assert result is None

    @pytest.mark.asyncio
    async def test_resolve_user_uuid_invalid_uuid_format(self):
        """Invalid UUID format returns None."""
        result = await resolve_user_uuid("not-a-valid-uuid")

        assert result is None

    @pytest.mark.asyncio
    async def test_resolve_user_uuid_empty_string(self):
        """Empty string returns None."""
        result = await resolve_user_uuid("")

        assert result is None


class TestAuthenticatedUserGetDbUserId:
    """Test AuthenticatedUser.get_db_user_id method."""

    @pytest.mark.asyncio
    async def test_get_db_user_id_resolves_legacy_format(self):
        """get_db_user_id resolves legacy format to UUID."""
        mock_user = MagicMock()
        mock_user.id = UUID("12345678-1234-5678-1234-567812345678")

        user = AuthenticatedUser(
            user_id="user_12345",
            token_type="access",
            github_username="testuser",
        )

        with patch("src.services.user_service.user_service") as mock_service:
            mock_service.get_by_github_id = AsyncMock(return_value=mock_user)

            result = await user.get_db_user_id()

            assert result == UUID("12345678-1234-5678-1234-567812345678")

    @pytest.mark.asyncio
    async def test_get_db_user_id_returns_none_when_not_found(self):
        """get_db_user_id returns None when user not in database."""
        user = AuthenticatedUser(
            user_id="user_99999",
            token_type="access",
            github_username="testuser",
        )

        with patch("src.services.user_service.user_service") as mock_service:
            mock_service.get_by_github_id = AsyncMock(return_value=None)

            result = await user.get_db_user_id()

            assert result is None
