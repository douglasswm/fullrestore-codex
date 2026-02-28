"""
Pricing API router.

Exposes DigitalOcean pricing data for frontend cost estimation.
Only Droplet pricing is available via DO API - all other prices are hardcoded.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.api.middleware.auth import AuthenticatedUser, get_current_user
from src.services.pricing.do_pricing import (
    DO_APP_PLATFORM_PRICES,
    DO_DATABASE_PRICES,
    DO_DROPLET_PRICES,
    DO_LOAD_BALANCER_PRICES,
)
from src.services.pricing_service import (
    PriceResult,
    UnknownSizeError,
    get_pricing_service,
)

router = APIRouter(prefix="/pricing", tags=["pricing"])


class AppPlatformPricing(BaseModel):
    """App Platform instance pricing."""

    instance_sizes: dict[str, float]  # {size_slug: monthly_price}
    source: str = "hardcoded"


class DropletPricing(BaseModel):
    """Droplet pricing with source tracking."""

    sizes: dict[str, float]  # {size_slug: monthly_price}
    source: str  # "live_api", "cached_api", or "hardcoded"
    cache_age_hours: float | None = None


class DatabasePricing(BaseModel):
    """Managed database pricing."""

    sizes: dict[str, dict[str, float]]  # {size_slug: {engine: price}}
    source: str = "hardcoded"


class LoadBalancerPricing(BaseModel):
    """Load balancer pricing."""

    sizes: dict[str, float]
    source: str = "hardcoded"


class DigitalOceanPricingResponse(BaseModel):
    """Complete DigitalOcean pricing response."""

    app_platform: AppPlatformPricing
    droplets: DropletPricing
    databases: DatabasePricing
    load_balancers: LoadBalancerPricing
    currency: str = "USD"
    pricing_note: str = "Droplet prices from live API (24h cache). Other prices are hardcoded estimates."


@router.get("/digitalocean", response_model=DigitalOceanPricingResponse)
async def get_digitalocean_pricing(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> DigitalOceanPricingResponse:
    """Get DigitalOcean pricing for all resource types.

    Returns:
        - App Platform: Hardcoded instance prices (no API available)
        - Droplets: Live API prices with 24h cache (falls back to hardcoded)
        - Databases: Hardcoded prices by engine type
        - Load Balancers: Hardcoded prices by size

    Note: Only Droplet pricing is available via DO API.
    All other prices are manually maintained estimates.
    """
    pricing_service = get_pricing_service()
    cache_stats = pricing_service.get_cache_stats()

    # Determine droplet pricing source
    droplet_source = "hardcoded"
    if cache_stats["has_api_token"]:
        droplet_source = "cached_api" if cache_stats["cache_age_hours"] is not None else "live_api"

    return DigitalOceanPricingResponse(
        app_platform=AppPlatformPricing(
            instance_sizes=DO_APP_PLATFORM_PRICES,
            source="hardcoded",
        ),
        droplets=DropletPricing(
            sizes=DO_DROPLET_PRICES,
            source=droplet_source,
            cache_age_hours=cache_stats.get("cache_age_hours"),
        ),
        databases=DatabasePricing(
            sizes=DO_DATABASE_PRICES,
            source="hardcoded",
        ),
        load_balancers=LoadBalancerPricing(
            sizes=DO_LOAD_BALANCER_PRICES,
            source="hardcoded",
        ),
        currency="USD",
        pricing_note="Droplet prices from live API (24h cache). Other prices are hardcoded estimates.",
    )


@router.get("/digitalocean/droplet/{size_slug}")
async def get_droplet_price(
    size_slug: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PriceResult:
    """Get live price for a specific Droplet size.

    Attempts to fetch from DO API first, falls back to hardcoded.

    Args:
        size_slug: DO size slug (e.g., "s-1vcpu-1gb")

    Returns:
        Price and source information
    """
    pricing_service = get_pricing_service()
    try:
        return await pricing_service.get_droplet_price(size_slug)
    except UnknownSizeError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/digitalocean/app-platform/{instance_size}")
async def get_app_platform_price(
    instance_size: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PriceResult:
    """Get price for App Platform instance size.

    Note: App Platform pricing is not available via DO API.
    Returns hardcoded prices only.

    Args:
        instance_size: Instance size slug (e.g., "basic-xs", "professional-xs")

    Returns:
        Price and source information
    """
    pricing_service = get_pricing_service()
    try:
        return await pricing_service.get_app_platform_price(instance_size)
    except UnknownSizeError as e:
        raise HTTPException(
            status_code=404,
            detail=f"{e}. Valid sizes: {list(DO_APP_PLATFORM_PRICES.keys())}",
        ) from e


@router.get("/digitalocean/database/{size_slug}/{engine}")
async def get_database_price(
    size_slug: str,
    engine: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PriceResult:
    """Get price for managed database.

    Note: Database pricing is not available via DO API.
    Returns hardcoded prices only.

    Args:
        size_slug: Database size slug (e.g., "db-s-1vcpu-1gb")
        engine: Database engine (pg, mysql, redis, mongodb, kafka, opensearch, valkey)

    Returns:
        Price and source information
    """
    pricing_service = get_pricing_service()
    try:
        return await pricing_service.get_database_price(size_slug, engine)
    except UnknownSizeError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/digitalocean/load-balancer/{size}")
async def get_load_balancer_price(
    size: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PriceResult:
    """Get price for load balancer.

    Args:
        size: Load balancer size (lb-small, lb-medium, lb-large)

    Returns:
        Price and source information
    """
    pricing_service = get_pricing_service()
    try:
        return await pricing_service.get_load_balancer_price(size)
    except UnknownSizeError as e:
        raise HTTPException(
            status_code=404,
            detail=f"{e}. Valid sizes: {list(DO_LOAD_BALANCER_PRICES.keys())}",
        ) from e
