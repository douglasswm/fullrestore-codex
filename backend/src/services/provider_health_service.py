"""
Provider health monitoring service.
T103 [US2] - Outage detection via status page APIs.
"""

from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel

from src.models.provider import ProviderHealth, ProviderType


class CachedHealth(BaseModel):
    """Cached health check result."""

    health: ProviderHealth
    cached_at: datetime


class ProviderHealthService:
    """Service for monitoring cloud provider health status."""

    # Status page URLs (Atlassian Statuspage API)
    STATUS_PAGE_URLS = {
        ProviderType.DIGITALOCEAN: "https://status.digitalocean.com/api/v2/status.json",
        ProviderType.CLOUDFLARE: "https://www.cloudflarestatus.com/api/v2/status.json",
    }

    # Health check cache
    _cache: dict[ProviderType, CachedHealth] = {}

    # Cache TTL in seconds
    cache_ttl_seconds: int = 300  # 5 minutes

    def _get_status_page_url(self, provider: ProviderType) -> str:
        """Get status page URL for a provider.

        Args:
            provider: Provider type

        Returns:
            Status page API URL
        """
        return self.STATUS_PAGE_URLS.get(
            provider,
            f"https://status.{provider.value}.com/api/v2/status.json",
        )

    def _is_healthy_status(self, indicator: str) -> bool:
        """Determine if status indicator means healthy.

        Args:
            indicator: Status indicator from API

        Returns:
            True if healthy enough for deployments
        """
        # 'none' = All good
        # 'minor' = Minor issues, still operational
        # 'major' = Major outage
        # 'critical' = Critical outage
        return indicator in ("none", "minor")

    async def _fetch_status_page(self, provider: ProviderType) -> dict[str, Any]:
        """Fetch status from provider's status page API.

        Args:
            provider: Provider type

        Returns:
            Status page response

        Raises:
            Exception: If fetch fails
        """
        url = self._get_status_page_url(provider)

        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=10.0)
            response.raise_for_status()
            return response.json()

    async def check_health(self, provider: ProviderType) -> ProviderHealth:
        """Check health status of a provider.

        Args:
            provider: Provider type

        Returns:
            Health status
        """
        now = datetime.now(UTC)

        # Check cache
        cached = self._cache.get(provider)
        if cached:
            age_seconds = (now - cached.cached_at).total_seconds()
            if age_seconds < self.cache_ttl_seconds:
                return cached.health

        try:
            data = await self._fetch_status_page(provider)

            status_info = data.get("status", {})
            indicator = status_info.get("indicator", "unknown")
            description = status_info.get("description", "Unknown status")

            is_healthy = self._is_healthy_status(indicator)

            health = ProviderHealth(
                provider=provider,
                is_healthy=is_healthy,
                status=indicator,
                message=description,
                last_checked=now,
            )

            # Update cache
            self._cache[provider] = CachedHealth(health=health, cached_at=now)

            return health

        except Exception as e:
            # Return unhealthy status if we can't check
            health = ProviderHealth(
                provider=provider,
                is_healthy=False,
                status="unknown",
                message=f"Unable to check status: {e!s}",
                last_checked=now,
            )

            return health

    async def check_all_providers(self) -> list[ProviderHealth]:
        """Check health of all supported providers.

        Returns:
            List of health statuses
        """
        health_statuses = []

        for provider in ProviderType:
            health = await self.check_health(provider)
            health_statuses.append(health)

        return health_statuses

    async def get_deployment_warnings(
        self,
        provider: ProviderType,
    ) -> list[str]:
        """Get deployment warnings based on provider health.

        Args:
            provider: Provider type

        Returns:
            List of warning messages (empty if healthy)
        """
        health = await self.check_health(provider)
        warnings = []

        if not health.is_healthy:
            if health.status == "major":
                warnings.append(
                    f"⚠️ {provider.value} is experiencing a major outage: {health.message}. "
                    "Deployments may fail or be delayed."
                )
            elif health.status == "critical":
                warnings.append(
                    f"🚨 {provider.value} is experiencing a critical outage: {health.message}. "
                    "Deployments are likely to fail."
                )
            else:
                warnings.append(f"⚠️ {provider.value} status is unavailable. Proceed with caution.")
        elif health.status == "minor":
            warnings.append(
                f"ℹ️ {provider.value} is experiencing degraded performance: {health.message}. "
                "Deployments may be slower than usual."
            )

        return warnings

    async def is_provider_available(self, provider: ProviderType) -> bool:
        """Check if provider is available for deployments.

        Args:
            provider: Provider type

        Returns:
            True if provider is available
        """
        health = await self.check_health(provider)
        return health.is_healthy

    def clear_cache(self) -> None:
        """Clear the health check cache."""
        self._cache.clear()

    def invalidate_provider(self, provider: ProviderType) -> None:
        """Invalidate cache for a specific provider.

        Args:
            provider: Provider to invalidate
        """
        if provider in self._cache:
            del self._cache[provider]


# Singleton instance
provider_health_service = ProviderHealthService()
