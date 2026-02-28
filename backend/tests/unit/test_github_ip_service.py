"""
Unit tests for GitHub IP allowlist service.
T200 Phase 0.3 - Security hardening for webhooks.
"""

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.github_ip_service import GitHubIPService


class TestIPRangeRefresh:
    """Test IP range refresh from GitHub API."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return GitHubIPService()

    @pytest.mark.asyncio
    async def test_refresh_fetches_from_meta_endpoint(self, service):
        """Refreshes IP ranges from GitHub /meta endpoint."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "hooks": ["192.30.252.0/22", "185.199.108.0/22"],
            "actions": ["20.57.0.0/16"],
        }
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            success = await service.refresh_ip_ranges()

        assert success is True
        assert service.webhook_cidr_count == 2

    @pytest.mark.asyncio
    async def test_refresh_handles_network_error(self, service):
        """Handles network errors gracefully."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(side_effect=Exception("Network error"))
            mock_client.return_value.__aenter__.return_value = mock_instance

            success = await service.refresh_ip_ranges()

        assert success is False
        assert service.webhook_cidr_count == 0

    @pytest.mark.asyncio
    async def test_refresh_parses_ipv4_and_ipv6(self, service):
        """Parses both IPv4 and IPv6 CIDR blocks."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "hooks": [
                "192.30.252.0/22",
                "2a0a:a440::/29",
            ],
            "actions": [],
        }
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            await service.refresh_ip_ranges()

        assert service.webhook_cidr_count == 2


class TestIPVerification:
    """Test IP address verification."""

    @pytest.fixture
    def service(self):
        """Service with pre-populated IP ranges."""
        svc = GitHubIPService()
        # Manually populate for testing
        import ipaddress

        svc._webhook_cidrs = [
            ipaddress.ip_network("192.30.252.0/22"),
            ipaddress.ip_network("185.199.108.0/22"),
        ]
        svc._last_fetch = time.time()
        return svc

    @pytest.mark.asyncio
    async def test_allows_github_ip(self, service):
        """Returns True for IP in GitHub range."""
        # 192.30.252.1 is in 192.30.252.0/22
        result = await service.is_github_webhook_ip("192.30.252.1")
        assert result is True

    @pytest.mark.asyncio
    async def test_blocks_non_github_ip(self, service):
        """Returns False for IP not in GitHub range."""
        result = await service.is_github_webhook_ip("8.8.8.8")
        assert result is False

    @pytest.mark.asyncio
    async def test_handles_invalid_ip(self, service):
        """Returns False for invalid IP format."""
        result = await service.is_github_webhook_ip("not-an-ip")
        assert result is False

    @pytest.mark.asyncio
    async def test_allows_when_cache_empty(self):
        """Allows request when no IP ranges cached (fail open)."""
        service = GitHubIPService()
        # Don't populate cache

        with patch.object(service, "refresh_ip_ranges", return_value=False):
            result = await service.is_github_webhook_ip("8.8.8.8")

        # Should allow (fail open) when can't verify
        assert result is True


class TestCacheBehavior:
    """Test caching of IP ranges."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return GitHubIPService()

    @pytest.mark.asyncio
    async def test_cache_valid_within_ttl(self, service):
        """Cache is valid within TTL."""
        import ipaddress

        service._webhook_cidrs = [ipaddress.ip_network("192.30.252.0/22")]
        service._last_fetch = time.time()

        assert service._is_cache_valid() is True

    @pytest.mark.asyncio
    async def test_cache_invalid_after_ttl(self, service):
        """Cache is invalid after TTL expires."""
        import ipaddress

        service._webhook_cidrs = [ipaddress.ip_network("192.30.252.0/22")]
        service._last_fetch = time.time() - 3700  # Over 1 hour

        assert service._is_cache_valid() is False

    @pytest.mark.asyncio
    async def test_refreshes_when_cache_expired(self, service):
        """Triggers refresh when cache is expired."""
        import ipaddress

        service._webhook_cidrs = [ipaddress.ip_network("192.30.252.0/22")]
        service._last_fetch = time.time() - 3700  # Expired

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "hooks": ["192.30.252.0/22"],
            "actions": [],
        }
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            # This should trigger a refresh
            await service.is_github_webhook_ip("192.30.252.1")

            # Verify refresh was called
            mock_instance.get.assert_called_once()
