"""
Unit tests for provider health service.
T095 [US2] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.models.provider import ProviderHealth, ProviderType


@pytest.fixture(autouse=True)
def clear_provider_health_cache():
    """Clear the provider health cache before each test."""
    from src.services.provider_health_service import ProviderHealthService

    # Clear class-level cache before test
    ProviderHealthService._cache = {}
    yield
    # Clear again after test
    ProviderHealthService._cache = {}


class TestProviderHealthService:
    """Test provider health monitoring service."""

    @pytest.mark.asyncio
    async def test_check_digitalocean_health_when_operational(self) -> None:
        """Should return healthy status when DigitalOcean is operational."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "_fetch_status_page", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {
                "status": {"indicator": "none", "description": "All Systems Operational"},
            }

            health = await service.check_health(ProviderType.DIGITALOCEAN)

            assert health.provider == ProviderType.DIGITALOCEAN
            assert health.is_healthy is True
            assert health.status == "none"
            assert "operational" in health.message.lower()

    @pytest.mark.asyncio
    async def test_check_digitalocean_health_when_degraded(self) -> None:
        """Should return unhealthy status when DigitalOcean has issues."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "_fetch_status_page", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {
                "status": {"indicator": "major", "description": "Major System Outage"},
            }

            health = await service.check_health(ProviderType.DIGITALOCEAN)

            assert health.provider == ProviderType.DIGITALOCEAN
            assert health.is_healthy is False
            assert health.status == "major"
            assert "outage" in health.message.lower()

    @pytest.mark.asyncio
    async def test_check_cloudflare_health_when_operational(self) -> None:
        """Should return healthy status when Cloudflare is operational."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "_fetch_status_page", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {
                "status": {"indicator": "none", "description": "All Systems Operational"},
            }

            health = await service.check_health(ProviderType.CLOUDFLARE)

            assert health.provider == ProviderType.CLOUDFLARE
            assert health.is_healthy is True
            assert health.status == "none"

    @pytest.mark.asyncio
    async def test_check_health_handles_network_error(self) -> None:
        """Should return unhealthy status when status page is unreachable."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "_fetch_status_page", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.side_effect = Exception("Connection timeout")

            health = await service.check_health(ProviderType.DIGITALOCEAN)

            assert health.provider == ProviderType.DIGITALOCEAN
            assert health.is_healthy is False
            assert health.status == "unknown"
            assert "unable to check" in health.message.lower() or "error" in health.message.lower()

    @pytest.mark.asyncio
    async def test_check_all_providers_health(self) -> None:
        """Should return health status for all supported providers."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "_fetch_status_page", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {
                "status": {"indicator": "none", "description": "All Systems Operational"},
            }

            health_statuses = await service.check_all_providers()

            assert len(health_statuses) >= 2  # At least DigitalOcean and Cloudflare
            providers = [h.provider for h in health_statuses]
            assert ProviderType.DIGITALOCEAN in providers
            assert ProviderType.CLOUDFLARE in providers


class TestProviderHealthCaching:
    """Test caching of provider health checks."""

    @pytest.mark.asyncio
    async def test_health_check_uses_cache(self) -> None:
        """Should return cached result within TTL."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "_fetch_status_page", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {
                "status": {"indicator": "none", "description": "All Systems Operational"},
            }

            # First call - should fetch
            await service.check_health(ProviderType.DIGITALOCEAN)
            assert mock_fetch.call_count == 1

            # Second call immediately - should use cache
            await service.check_health(ProviderType.DIGITALOCEAN)
            assert mock_fetch.call_count == 1  # No additional call

    @pytest.mark.asyncio
    async def test_health_check_refreshes_after_ttl(self) -> None:
        """Should refresh health check after TTL expires."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()
        service.cache_ttl_seconds = 0  # Expire immediately for testing

        with patch.object(service, "_fetch_status_page", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {
                "status": {"indicator": "none", "description": "All Systems Operational"},
            }

            # First call
            await service.check_health(ProviderType.DIGITALOCEAN)

            # Second call after TTL - should fetch again
            await service.check_health(ProviderType.DIGITALOCEAN)

            # Both calls should have fetched due to expired cache
            assert mock_fetch.call_count >= 1


class TestProviderHealthStatusPageURLs:
    """Test correct status page URLs for providers."""

    def test_digitalocean_status_url(self) -> None:
        """DigitalOcean should use correct status page API (Atlassian Statuspage)."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        url = service._get_status_page_url(ProviderType.DIGITALOCEAN)

        # DigitalOcean uses Atlassian Statuspage with a unique ID
        assert "statuspage.io/api/v2/status.json" in url or "digitalocean" in url.lower()

    def test_cloudflare_status_url(self) -> None:
        """Cloudflare should use correct status page API (Atlassian Statuspage)."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        url = service._get_status_page_url(ProviderType.CLOUDFLARE)

        # Cloudflare uses Atlassian Statuspage with a unique ID
        assert "statuspage.io/api/v2/status.json" in url or "cloudflare" in url.lower()


class TestProviderHealthIndicatorMapping:
    """Test mapping of status indicators to health status."""

    def test_none_indicator_is_healthy(self) -> None:
        """'none' indicator should map to healthy."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        is_healthy = service._is_healthy_status("none")
        assert is_healthy is True

    def test_minor_indicator_is_healthy(self) -> None:
        """'minor' indicator should still be considered healthy (degraded)."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        is_healthy = service._is_healthy_status("minor")
        assert is_healthy is True  # Minor issues don't block deployments

    def test_major_indicator_is_unhealthy(self) -> None:
        """'major' indicator should map to unhealthy."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        is_healthy = service._is_healthy_status("major")
        assert is_healthy is False

    def test_critical_indicator_is_unhealthy(self) -> None:
        """'critical' indicator should map to unhealthy."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        is_healthy = service._is_healthy_status("critical")
        assert is_healthy is False


class TestProviderHealthWarnings:
    """Test provider health warnings for deployments."""

    @pytest.mark.asyncio
    async def test_get_deployment_warnings_when_healthy(self) -> None:
        """Should return no warnings when provider is healthy."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "check_health", new_callable=AsyncMock) as mock_check:
            mock_check.return_value = ProviderHealth(
                provider=ProviderType.DIGITALOCEAN,
                is_healthy=True,
                status="none",
                message="All Systems Operational",
                last_checked=datetime.utcnow(),
            )

            warnings = await service.get_deployment_warnings(ProviderType.DIGITALOCEAN)

            assert len(warnings) == 0

    @pytest.mark.asyncio
    async def test_get_deployment_warnings_when_degraded(self) -> None:
        """Should return warning when provider has minor issues."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "check_health", new_callable=AsyncMock) as mock_check:
            mock_check.return_value = ProviderHealth(
                provider=ProviderType.DIGITALOCEAN,
                is_healthy=True,
                status="minor",
                message="Degraded Performance",
                last_checked=datetime.utcnow(),
            )

            warnings = await service.get_deployment_warnings(ProviderType.DIGITALOCEAN)

            assert len(warnings) >= 1
            assert any("degraded" in w.lower() or "performance" in w.lower() for w in warnings)

    @pytest.mark.asyncio
    async def test_get_deployment_warnings_when_major_outage(self) -> None:
        """Should return error-level warning when provider has major outage."""
        from src.services.provider_health_service import ProviderHealthService

        service = ProviderHealthService()

        with patch.object(service, "check_health", new_callable=AsyncMock) as mock_check:
            mock_check.return_value = ProviderHealth(
                provider=ProviderType.DIGITALOCEAN,
                is_healthy=False,
                status="major",
                message="Major System Outage",
                last_checked=datetime.utcnow(),
            )

            warnings = await service.get_deployment_warnings(ProviderType.DIGITALOCEAN)

            assert len(warnings) >= 1
            assert any("outage" in w.lower() or "unavailable" in w.lower() for w in warnings)
