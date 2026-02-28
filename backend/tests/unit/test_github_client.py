"""
Unit tests for the resilient GitHub client.
T200 Phase 0 - Security hardening prerequisites.

Tests for:
- Pre-flight rate limit checks
- Retry with exponential backoff
- Specific error type handling
"""

import time
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.services.github_client import (
    GitHubAPIError,
    GitHubErrorType,
    ResilientGitHubClient,
)


class TestRateLimitPrecheck:
    """Test pre-flight rate limit checking."""

    @pytest.fixture
    def client(self):
        """Fresh client instance."""
        return ResilientGitHubClient()

    @pytest.mark.asyncio
    async def test_preflight_check_allows_when_remaining(self, client):
        """Request proceeds when rate limit remaining > 0."""
        client._rate_limit_remaining = 100
        client._rate_limit_reset = time.time() + 3600

        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"test": "data"}
            mock_response.headers = {
                "X-RateLimit-Remaining": "99",
                "X-RateLimit-Reset": str(int(time.time()) + 3600),
            }

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await client.get("/test", "test_token")

        assert result == {"test": "data"}

    @pytest.mark.asyncio
    async def test_preflight_check_blocks_when_exhausted(self, client):
        """Request blocked when rate limit remaining = 0 and not reset."""
        client._rate_limit_remaining = 0
        client._rate_limit_reset = time.time() + 3600  # Reset in 1 hour

        with pytest.raises(GitHubAPIError) as exc_info:
            await client.get("/test", "test_token")

        assert exc_info.value.error_type == GitHubErrorType.RATE_LIMIT
        assert exc_info.value.reset_at is not None

    @pytest.mark.asyncio
    async def test_preflight_allows_after_reset_time(self, client):
        """Request allowed if rate limit has reset."""
        client._rate_limit_remaining = 0
        client._rate_limit_reset = time.time() - 60  # Reset 1 minute ago

        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"test": "data"}
            mock_response.headers = {
                "X-RateLimit-Remaining": "5000",
                "X-RateLimit-Reset": str(int(time.time()) + 3600),
            }

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await client.get("/test", "test_token")

        assert result == {"test": "data"}


class TestRetryOnNetworkError:
    """Test retry logic for network errors."""

    @pytest.fixture
    def client(self):
        """Fresh client instance."""
        return ResilientGitHubClient(max_retries=3)

    @pytest.mark.asyncio
    async def test_retries_on_connection_error(self, client):
        """Retries on connection errors with exponential backoff."""
        call_count = 0

        async def side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise httpx.ConnectError("Connection failed")
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"success": True}
            mock_response.headers = {
                "X-RateLimit-Remaining": "5000",
                "X-RateLimit-Reset": str(int(time.time()) + 3600),
            }
            return mock_response

        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(side_effect=side_effect)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await client.get("/test", "test_token")

        assert call_count == 3
        assert result == {"success": True}

    @pytest.mark.asyncio
    async def test_gives_up_after_max_retries(self, client):
        """Raises error after max retries exhausted."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(side_effect=httpx.ConnectError("Connection failed"))
            mock_client.return_value.__aenter__.return_value = mock_instance

            with pytest.raises(GitHubAPIError) as exc_info:
                await client.get("/test", "test_token")

        assert exc_info.value.error_type == GitHubErrorType.SERVER

    @pytest.mark.asyncio
    async def test_retries_on_timeout(self, client):
        """Retries on timeout errors."""
        call_count = 0

        async def side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise httpx.TimeoutException("Request timed out")
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"data": "value"}
            mock_response.headers = {
                "X-RateLimit-Remaining": "5000",
                "X-RateLimit-Reset": str(int(time.time()) + 3600),
            }
            return mock_response

        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(side_effect=side_effect)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await client.get("/test", "test_token")

        assert call_count == 2
        assert result == {"data": "value"}


class TestSpecificErrorCodes:
    """Test specific HTTP error code handling."""

    @pytest.fixture
    def client(self):
        """Fresh client instance."""
        return ResilientGitHubClient()

    @pytest.mark.asyncio
    async def test_404_raises_not_found(self, client):
        """404 response raises NOT_FOUND error type."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 404
            mock_response.json.return_value = {"message": "Not Found"}
            mock_response.headers = {}

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            with pytest.raises(GitHubAPIError) as exc_info:
                await client.get("/repos/owner/nonexistent", "test_token")

        assert exc_info.value.error_type == GitHubErrorType.NOT_FOUND

    @pytest.mark.asyncio
    async def test_409_raises_conflict(self, client):
        """409 response raises CONFLICT error type."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 409
            mock_response.json.return_value = {"message": "Conflict"}
            mock_response.headers = {}

            mock_instance = AsyncMock()
            mock_instance.post = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            with pytest.raises(GitHubAPIError) as exc_info:
                await client.post("/repos/owner/repo/git/refs", "test_token", {})

        assert exc_info.value.error_type == GitHubErrorType.CONFLICT

    @pytest.mark.asyncio
    async def test_422_raises_validation(self, client):
        """422 response raises VALIDATION error type."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 422
            mock_response.json.return_value = {
                "message": "Validation Failed",
                "errors": [{"field": "ref", "code": "invalid"}],
            }
            mock_response.headers = {}

            mock_instance = AsyncMock()
            mock_instance.post = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            with pytest.raises(GitHubAPIError) as exc_info:
                await client.post("/repos/owner/repo/pulls", "test_token", {})

        assert exc_info.value.error_type == GitHubErrorType.VALIDATION

    @pytest.mark.asyncio
    async def test_403_without_rate_limit_raises_auth(self, client):
        """403 response without rate limit header raises AUTH error."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 403
            mock_response.json.return_value = {"message": "Forbidden"}
            mock_response.headers = {"X-RateLimit-Remaining": "100"}

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            with pytest.raises(GitHubAPIError) as exc_info:
                await client.get("/repos/private/repo", "test_token")

        assert exc_info.value.error_type == GitHubErrorType.AUTH

    @pytest.mark.asyncio
    async def test_403_with_rate_limit_zero_raises_rate_limit(self, client):
        """403 with rate limit exhausted raises RATE_LIMIT error."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 403
            mock_response.json.return_value = {"message": "Rate limit exceeded"}
            mock_response.headers = {
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(int(time.time()) + 3600),
            }

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            with pytest.raises(GitHubAPIError) as exc_info:
                await client.get("/test", "test_token")

        assert exc_info.value.error_type == GitHubErrorType.RATE_LIMIT

    @pytest.mark.asyncio
    async def test_5xx_raises_server_error(self, client):
        """5xx response raises SERVER error type."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 503
            mock_response.json.return_value = {"message": "Service Unavailable"}
            mock_response.headers = {}

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            with pytest.raises(GitHubAPIError) as exc_info:
                await client.get("/test", "test_token")

        assert exc_info.value.error_type == GitHubErrorType.SERVER


class TestRateLimitHeaderTracking:
    """Test tracking of rate limit headers."""

    @pytest.fixture
    def client(self):
        """Fresh client instance."""
        return ResilientGitHubClient()

    @pytest.mark.asyncio
    async def test_updates_remaining_from_response(self, client):
        """Updates rate limit remaining from response headers."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {}
            mock_response.headers = {
                "X-RateLimit-Remaining": "4999",
                "X-RateLimit-Reset": str(int(time.time()) + 3600),
            }

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            await client.get("/test", "test_token")

        assert client._rate_limit_remaining == 4999

    @pytest.mark.asyncio
    async def test_updates_reset_from_response(self, client):
        """Updates rate limit reset time from response headers."""
        reset_time = int(time.time()) + 7200

        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {}
            mock_response.headers = {
                "X-RateLimit-Remaining": "5000",
                "X-RateLimit-Reset": str(reset_time),
            }

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            await client.get("/test", "test_token")

        assert client._rate_limit_reset == reset_time
