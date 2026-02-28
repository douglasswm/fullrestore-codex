"""DigitalOcean Live Pricing Service.

Fetches live pricing from DO API with fallback to hardcoded values.
Only Droplet pricing is available via API - database/app platform prices
are hardcoded as DO doesn't expose them via API.

API Reference: https://docs.digitalocean.com/reference/api/api-reference/#operation/sizes_list
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Literal

import httpx
from pydantic import BaseModel

from src.services.pricing.do_pricing import (
    DO_APP_PLATFORM_PRICES,
    DO_DATABASE_PRICES,
    DO_DROPLET_PRICES,
    DO_LOAD_BALANCER_PRICES,
    DO_REGISTRY_PRICES,
)

logger = logging.getLogger(__name__)


class PriceResult(BaseModel):
    """Result of a price lookup."""

    price: float
    source: Literal["live_api", "cached_api", "hardcoded"]


class UnknownSizeError(Exception):
    """Raised when a size slug is not found in any pricing source."""

    pass


class DOPricingService:
    """Fetches live pricing from DO API with fallback to hardcoded values.

    DO API only exposes Droplet pricing via /v2/sizes endpoint.
    Database, App Platform, and other resource prices are not available
    via API and must be hardcoded (manually maintained).

    Caches API responses for 24 hours to reduce API calls and provide
    resilience against API unavailability.
    """

    CACHE_TTL_HOURS = 24
    DO_API_BASE_URL = "https://api.digitalocean.com/v2"

    def __init__(self, api_token: str | None = None) -> None:
        """Initialize the pricing service.

        Args:
            api_token: Optional DO API token. If not provided, will only
                       use hardcoded prices.
        """
        self.api_token = api_token
        self._droplet_price_cache: dict[str, tuple[float, datetime]] = {}
        self._cache_lock = asyncio.Lock()
        self._all_sizes_cache: dict[str, float] | None = None
        self._all_sizes_cache_time: datetime | None = None

    async def get_droplet_price(self, size_slug: str) -> PriceResult:
        """Get monthly price for a Droplet size.

        Attempts to fetch from DO API first, falls back to hardcoded.

        Args:
            size_slug: DO size slug (e.g., "s-1vcpu-1gb")

        Returns:
            PriceResult with price and source

        Raises:
            UnknownSizeError: If size not found in any source
        """
        # Check cache first
        cached = await self._get_cached_droplet_price(size_slug)
        if cached:
            return PriceResult(price=cached, source="cached_api")

        # Try to fetch from API if we have a token
        if self.api_token:
            try:
                api_price = await self._fetch_droplet_price_from_api(size_slug)
                if api_price is not None:
                    await self._cache_droplet_price(size_slug, api_price)
                    return PriceResult(price=api_price, source="live_api")
            except Exception as e:
                logger.warning(f"Failed to fetch price from DO API: {e}")

        # Fallback to hardcoded
        hardcoded = DO_DROPLET_PRICES.get(size_slug)
        if hardcoded is not None:
            return PriceResult(price=hardcoded, source="hardcoded")

        raise UnknownSizeError(f"Unknown droplet size: {size_slug}")

    async def get_database_price(
        self,
        size_slug: str,
        engine: str,
    ) -> PriceResult:
        """Get monthly price for a managed database.

        Note: DO API does not expose database pricing, so this always
        returns hardcoded values.

        Args:
            size_slug: DO database size slug (e.g., "db-s-1vcpu-1gb")
            engine: Database engine (pg, mysql, redis, mongodb, etc.)

        Returns:
            PriceResult with price and source

        Raises:
            UnknownSizeError: If size/engine combination not found
        """
        size_prices = DO_DATABASE_PRICES.get(size_slug, {})
        price = size_prices.get(engine)
        if price is not None:
            return PriceResult(price=price, source="hardcoded")

        raise UnknownSizeError(f"Unknown database size/engine: {size_slug}/{engine}")

    async def get_app_platform_price(self, instance_size: str) -> PriceResult:
        """Get monthly price for App Platform instance.

        Note: DO API does not expose App Platform pricing, so this always
        returns hardcoded values.

        Args:
            instance_size: App Platform instance size (e.g., "basic-xs")

        Returns:
            PriceResult with price and source

        Raises:
            UnknownSizeError: If instance size not found
        """
        price = DO_APP_PLATFORM_PRICES.get(instance_size)
        if price is not None:
            return PriceResult(price=price, source="hardcoded")

        raise UnknownSizeError(f"Unknown App Platform size: {instance_size}")

    async def get_load_balancer_price(self, size: str) -> PriceResult:
        """Get monthly price for Load Balancer.

        Args:
            size: Load balancer size (lb-small, lb-medium, lb-large)

        Returns:
            PriceResult with price and source

        Raises:
            UnknownSizeError: If size not found
        """
        price = DO_LOAD_BALANCER_PRICES.get(size)
        if price is not None:
            return PriceResult(price=price, source="hardcoded")

        raise UnknownSizeError(f"Unknown load balancer size: {size}")

    async def get_registry_price(self, tier: str) -> PriceResult:
        """Get monthly price for Container Registry.

        Args:
            tier: Registry tier (starter, basic, professional)

        Returns:
            PriceResult with price and source

        Raises:
            UnknownSizeError: If tier not found
        """
        price = DO_REGISTRY_PRICES.get(tier)
        if price is not None:
            return PriceResult(price=price, source="hardcoded")

        raise UnknownSizeError(f"Unknown registry tier: {tier}")

    async def _get_cached_droplet_price(self, size_slug: str) -> float | None:
        """Get cached droplet price if not expired."""
        async with self._cache_lock:
            if size_slug in self._droplet_price_cache:
                price, cached_at = self._droplet_price_cache[size_slug]
                age_hours = (datetime.now(UTC) - cached_at).total_seconds() / 3600
                if age_hours < self.CACHE_TTL_HOURS:
                    return price
                # Cache expired, remove it
                del self._droplet_price_cache[size_slug]
            return None

    async def _cache_droplet_price(self, size_slug: str, price: float) -> None:
        """Cache a droplet price."""
        async with self._cache_lock:
            self._droplet_price_cache[size_slug] = (price, datetime.now(UTC))

    async def _fetch_droplet_price_from_api(self, size_slug: str) -> float | None:
        """Fetch droplet price from DO API.

        Args:
            size_slug: DO size slug

        Returns:
            Monthly price in USD, or None if not found
        """
        # Check if we have a recent cache of all sizes
        if self._all_sizes_cache and self._all_sizes_cache_time:
            age_hours = (datetime.now(UTC) - self._all_sizes_cache_time).total_seconds() / 3600
            if age_hours < self.CACHE_TTL_HOURS:
                return self._all_sizes_cache.get(size_slug)

        # Fetch all sizes from API
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.DO_API_BASE_URL}/sizes",
                params={"per_page": 200},
                headers={"Authorization": f"Bearer {self.api_token}"},
            )
            response.raise_for_status()
            data = response.json()

        # Cache all sizes
        self._all_sizes_cache = {}
        for size in data.get("sizes", []):
            slug = size.get("slug")
            price_monthly = size.get("price_monthly")
            if slug and price_monthly is not None:
                self._all_sizes_cache[slug] = float(price_monthly)
                # Also update individual cache
                await self._cache_droplet_price(slug, float(price_monthly))

        self._all_sizes_cache_time = datetime.now(UTC)
        logger.info(f"Cached {len(self._all_sizes_cache)} DO droplet prices from API")

        return self._all_sizes_cache.get(size_slug)

    async def refresh_cache(self) -> int:
        """Force refresh the price cache from DO API.

        Returns:
            Number of prices cached

        Raises:
            Exception if API call fails
        """
        if not self.api_token:
            raise ValueError("No API token configured for price refresh")

        # Clear existing caches
        async with self._cache_lock:
            self._droplet_price_cache.clear()
            self._all_sizes_cache = None
            self._all_sizes_cache_time = None

        # Fetch fresh data
        await self._fetch_droplet_price_from_api("dummy")

        return len(self._all_sizes_cache or {})

    def get_cache_stats(self) -> dict:
        """Get statistics about the price cache.

        Returns:
            Dict with cache statistics
        """
        cache_age_hours = None
        if self._all_sizes_cache_time:
            cache_age_hours = (datetime.now(UTC) - self._all_sizes_cache_time).total_seconds() / 3600

        return {
            "cached_droplet_count": len(self._all_sizes_cache or {}),
            "cache_age_hours": round(cache_age_hours, 2) if cache_age_hours else None,
            "has_api_token": bool(self.api_token),
            "cache_ttl_hours": self.CACHE_TTL_HOURS,
        }


# Factory function to create pricing service with credentials from settings
def get_pricing_service() -> DOPricingService:
    """Get a DOPricingService instance with API token from settings if available."""
    import os

    from src.config.settings import get_settings

    settings = get_settings()

    # Try to get DO token from multiple sources:
    # 1. Environment variable (for development/testing)
    # 2. Settings (if configured)
    api_token = os.environ.get("DIGITALOCEAN_TOKEN") or os.environ.get("DO_API_TOKEN")

    # Check settings if available
    if not api_token and hasattr(settings, "digitalocean_token"):
        api_token = settings.digitalocean_token

    # Log whether we have live pricing available
    if api_token:
        import logging

        logging.getLogger(__name__).info("DO pricing service initialized with live API access")
    else:
        import logging

        logging.getLogger(__name__).debug("DO pricing service using hardcoded prices (no API token configured)")

    return DOPricingService(api_token=api_token)


# Singleton instance for convenience
_pricing_service: DOPricingService | None = None


async def get_droplet_price(
    size_slug: str,
    api_token: str | None = None,
) -> PriceResult:
    """Convenience function to get droplet price.

    Args:
        size_slug: DO size slug
        api_token: Optional DO API token for live pricing

    Returns:
        PriceResult with price and source
    """
    service = DOPricingService(api_token=api_token)
    return await service.get_droplet_price(size_slug)
