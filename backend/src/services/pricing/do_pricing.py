"""DigitalOcean Pricing Data and Cost Calculator.

Pricing data sources:
- Droplets: https://docs.digitalocean.com/products/droplets/details/pricing/
- App Platform: https://docs.digitalocean.com/products/app-platform/details/pricing/
- Databases: https://www.digitalocean.com/pricing/managed-databases
- Kubernetes: https://docs.digitalocean.com/products/kubernetes/details/pricing/

API endpoints for live pricing:
- Droplets: GET /v2/sizes (includes price_monthly, price_hourly)
- Kubernetes options: GET /v2/kubernetes/options (no pricing, uses droplet sizes)
- App Platform: GET /v2/apps/tiers/instance_sizes (may be deprecated)
- Databases: GET /v2/databases/options (no pricing data)

Last updated: 2026-01-30
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from src.models.deployment_intent import ScalingTier

# =============================================================================
# Enums (kept for pricing type hints)
# =============================================================================


class DatabaseEngine(str, Enum):
    """Supported DigitalOcean managed database engines."""

    POSTGRES = "pg"
    MYSQL = "mysql"
    REDIS = "redis"
    MONGODB = "mongodb"
    KAFKA = "kafka"
    OPENSEARCH = "opensearch"
    VALKEY = "valkey"


class LoadBalancerSize(str, Enum):
    """Load balancer size tiers."""

    SMALL = "lb-small"
    MEDIUM = "lb-medium"
    LARGE = "lb-large"


class RegistryTier(str, Enum):
    """Container registry subscription tiers."""

    STARTER = "starter"
    BASIC = "basic"
    PROFESSIONAL = "professional"


# =============================================================================
# ScalingTier to Instance Size Mapping (Canonical Source of Truth)
# =============================================================================
# This mapping is the SINGLE source of truth for mapping ScalingTier to
# DigitalOcean App Platform instance slugs. Used by:
# - Terraform generation (via terraform_agent)
# - Preview endpoint (cost estimation)
# Uses legacy slugs which are still valid and have matching prices in DO_APP_PLATFORM_PRICES

TIER_TO_INSTANCE_SIZE: dict[ScalingTier, str] = {
    ScalingTier.FREE: "basic-xxs",  # $0/mo - Static sites only
    ScalingTier.STARTER: "basic-xs",  # $5/mo - Shared CPU
    ScalingTier.BASIC: "basic-s",  # $10/mo - Shared CPU
    ScalingTier.PROFESSIONAL: "professional-xs",  # $29/mo - Dedicated CPU
    ScalingTier.PRODUCTION: "professional-s",  # $39/mo - Dedicated CPU
    ScalingTier.ENTERPRISE: "professional-m",  # $78/mo - Dedicated CPU
}


# =============================================================================
# Pricing Data
# =============================================================================

DO_DROPLET_PRICES: dict[str, float] = {
    # Basic (shared CPU)
    "s-1vcpu-512mb-10gb": 4.0,
    "s-1vcpu-1gb": 6.0,
    "s-1vcpu-1gb-amd": 7.0,
    "s-1vcpu-1gb-intel": 7.0,
    "s-1vcpu-2gb": 12.0,
    "s-1vcpu-2gb-amd": 14.0,
    "s-1vcpu-2gb-intel": 14.0,
    "s-2vcpu-2gb": 18.0,
    "s-2vcpu-2gb-amd": 21.0,
    "s-2vcpu-2gb-intel": 21.0,
    "s-2vcpu-4gb": 24.0,
    "s-2vcpu-4gb-amd": 28.0,
    "s-2vcpu-4gb-intel": 28.0,
    "s-4vcpu-8gb": 48.0,
    "s-4vcpu-8gb-amd": 56.0,
    "s-4vcpu-8gb-intel": 56.0,
    "s-8vcpu-16gb": 96.0,
    # General Purpose (dedicated CPU)
    "g-2vcpu-8gb": 63.0,
    "gd-2vcpu-8gb": 68.0,
    "g-4vcpu-16gb": 126.0,
    "gd-4vcpu-16gb": 136.0,
    "g-8vcpu-32gb": 252.0,
    "gd-8vcpu-32gb": 272.0,
    "g-16vcpu-64gb": 504.0,
    "gd-16vcpu-64gb": 544.0,
    # CPU-Optimized
    "c-2": 42.0,
    "c2-2vcpu-4gb": 42.0,
    "c-4": 84.0,
    "c2-4vcpu-8gb": 84.0,
    "c-8": 168.0,
    "c2-8vcpu-16gb": 168.0,
    "c-16": 336.0,
    "c2-16vcpu-32gb": 336.0,
    # Memory-Optimized
    "m-2vcpu-16gb": 84.0,
    "m3-2vcpu-16gb": 90.0,
    "m-4vcpu-32gb": 168.0,
    "m3-4vcpu-32gb": 180.0,
    "m-8vcpu-64gb": 336.0,
    "m3-8vcpu-64gb": 360.0,
    # Storage-Optimized
    "so-2vcpu-16gb": 131.0,
    "so1_5-2vcpu-16gb": 155.0,
    "so-4vcpu-32gb": 262.0,
    "so1_5-4vcpu-32gb": 310.0,
    # GPU Droplets
    "gpu-h100x1-80gb-400": 4231.0,
    "gpu-h100x8-640gb-3200": 33852.0,
}

DO_DATABASE_PRICES: dict[str, dict[str, float]] = {
    "db-s-1vcpu-1gb": {"pg": 15.0, "mysql": 15.0, "redis": 15.0, "mongodb": 15.0, "valkey": 15.0},
    "db-s-1vcpu-2gb": {"pg": 30.0, "mysql": 30.0, "redis": 30.0, "mongodb": 30.0, "valkey": 30.0},
    "db-s-2vcpu-4gb": {
        "pg": 60.0,
        "mysql": 60.0,
        "redis": 60.0,
        "mongodb": 60.0,
        "kafka": 100.0,
        "opensearch": 80.0,
        "valkey": 60.0,
    },
    "db-s-4vcpu-8gb": {
        "pg": 120.0,
        "mysql": 120.0,
        "redis": 120.0,
        "mongodb": 120.0,
        "kafka": 200.0,
        "opensearch": 160.0,
        "valkey": 120.0,
    },
    "db-s-6vcpu-16gb": {
        "pg": 240.0,
        "mysql": 240.0,
        "redis": 240.0,
        "mongodb": 240.0,
        "kafka": 400.0,
        "opensearch": 320.0,
        "valkey": 240.0,
    },
    "db-s-8vcpu-32gb": {
        "pg": 480.0,
        "mysql": 480.0,
        "redis": 480.0,
        "mongodb": 480.0,
        "kafka": 600.0,
        "opensearch": 640.0,
        "valkey": 480.0,
    },
    "db-s-16vcpu-64gb": {
        "pg": 960.0,
        "mysql": 960.0,
        "redis": 960.0,
        "mongodb": 960.0,
        "kafka": 1000.0,
        "opensearch": 1280.0,
        "valkey": 960.0,
    },
}

DO_LOAD_BALANCER_PRICES: dict[str, float] = {"lb-small": 12.0, "lb-medium": 36.0, "lb-large": 72.0}
DO_REGISTRY_PRICES: dict[str, float] = {"starter": 0.0, "basic": 5.0, "professional": 20.0}
# App Platform pricing (updated May 2024 - tiers deprecated, now instance-based)
# Source: https://docs.digitalocean.com/products/app-platform/details/pricing/
DO_APP_PLATFORM_PRICES: dict[str, float] = {
    # Shared CPU instances
    "apps-s-1vcpu-0.5gb": 5.0,
    "apps-s-1vcpu-1gb-fixed": 10.0,
    "apps-s-1vcpu-1gb": 12.0,
    "apps-s-1vcpu-2gb": 25.0,
    "apps-s-2vcpu-4gb": 50.0,
    # Dedicated CPU instances (support autoscaling)
    "apps-d-1vcpu-0.5gb": 29.0,
    "apps-d-1vcpu-1gb": 34.0,
    "apps-d-1vcpu-2gb": 39.0,
    "apps-d-1vcpu-4gb": 49.0,
    "apps-d-2vcpu-4gb": 78.0,
    "apps-d-2vcpu-8gb": 98.0,
    "apps-d-4vcpu-8gb": 156.0,
    "apps-d-4vcpu-16gb": 196.0,
    "apps-d-8vcpu-32gb": 392.0,
    # Legacy slugs (for backward compatibility with existing deployments)
    "basic-xxs": 0.0,  # Static sites (free tier)
    "basic-xs": 5.0,  # Maps to apps-s-1vcpu-0.5gb
    "basic-s": 10.0,  # Maps to apps-s-1vcpu-1gb-fixed
    "basic-m": 25.0,  # Maps to apps-s-1vcpu-2gb
    "professional-xs": 29.0,  # Maps to apps-d-1vcpu-0.5gb
    "professional-s": 39.0,  # Maps to apps-d-1vcpu-2gb
    "professional-m": 78.0,  # Maps to apps-d-2vcpu-4gb
    "professional-l": 156.0,  # Maps to apps-d-4vcpu-8gb
    "professional-xl": 392.0,  # Maps to apps-d-8vcpu-32gb
}

# Kubernetes pricing
# Note: DigitalOcean K8s control plane is FREE (unlike AWS EKS at $72/cluster)
# High Availability for control plane is an optional add-on
DO_KUBERNETES_CONTROL_PLANE: float = 0.0  # Control plane is free
DO_KUBERNETES_HA_ADDON: float = 40.0  # Optional HA control plane add-on
# Legacy constant for backward compatibility (was incorrectly set to $72 like AWS EKS)
DO_KUBERNETES_ADDITIONAL_CLUSTER: float = 0.0  # Control plane is free for all clusters
DO_SPACES_BASE_PRICE: float = 5.0
DO_SPACES_OVERAGE_PER_GB: float = 0.02
DO_SPACES_TRANSFER_PER_GB: float = 0.01
DO_BLOCK_VOLUME_PRICE_PER_GB: float = 0.10
DO_RESERVED_IP_PRICE: float = 5.0

# Category mapping for cost breakdown
RESOURCE_CATEGORIES: dict[str, str] = {
    "droplet": "compute",
    "app_platform": "compute",
    "database": "database",
    "kubernetes_cluster": "kubernetes",
    "load_balancer": "networking",
    "vpc": "networking",
    "firewall": "networking",
    "reserved_ip": "networking",
    "domain": "networking",
    "dns_record": "networking",
    "spaces_bucket": "storage",
    "block_volume": "storage",
    "container_registry": "storage",
    "uptime_check": "monitoring",
    "monitor_alert": "monitoring",
}


# =============================================================================
# Cost Calculator Functions
# =============================================================================


class PricingResult:
    """Result of a cost calculation with source information."""

    # Disclaimer messages based on pricing source
    DISCLAIMERS = {
        "live_api": "Prices from DigitalOcean API. Actual costs may vary based on usage.",
        "cached_api": "Prices from cached DigitalOcean API data (up to 24h old). Actual costs may vary.",
        "hardcoded": "Estimated prices. Connect your DigitalOcean account for live pricing.",
        "resource_estimate": "Estimated from resource specifications. Actual costs may vary.",
        "fallback": "Estimated prices (pricing service unavailable). Actual costs may vary.",
    }

    def __init__(
        self,
        monthly: float,
        hourly: float,
        source: str = "hardcoded",
        breakdown: dict[str, float] | None = None,
    ):
        self.monthly = monthly
        self.hourly = hourly
        self.source = source  # "live_api", "cached_api", "hardcoded", "resource_estimate", "fallback"
        self.breakdown = breakdown or {}
        self.disclaimer = self.DISCLAIMERS.get(source, "Estimated prices. Actual costs may vary.")

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for API responses."""
        return {
            "monthly": round(self.monthly, 2),
            "hourly": round(self.hourly, 4),
            "currency": "USD",
            "source": self.source,
            "disclaimer": self.disclaimer,
            "breakdown": {k: round(v, 2) for k, v in self.breakdown.items()} if self.breakdown else None,
        }


def calculate_droplet_cost(size: str, count: int = 1) -> float:
    """Calculate monthly cost for droplet(s) using hardcoded prices."""
    return DO_DROPLET_PRICES.get(size, 6.0) * count


async def calculate_droplet_cost_live(
    size: str,
    count: int = 1,
    api_token: str | None = None,
) -> PricingResult:
    """Calculate monthly cost for droplet(s) with live pricing.

    Args:
        size: Droplet size slug
        count: Number of droplets
        api_token: Optional DO API token for live pricing

    Returns:
        PricingResult with price and source information
    """
    from src.services.pricing_service import DOPricingService

    service = DOPricingService(api_token=api_token)
    try:
        result = await service.get_droplet_price(size)
        monthly = result.price * count
        return PricingResult(
            monthly=monthly,
            hourly=monthly / 730,
            source=result.source,
        )
    except Exception:
        # Fallback to hardcoded
        monthly = calculate_droplet_cost(size, count)
        return PricingResult(
            monthly=monthly,
            hourly=monthly / 730,
            source="hardcoded",
        )


def calculate_database_cost(
    size: str,
    engine: DatabaseEngine | str,
    num_nodes: int = 1,
) -> float:
    """Calculate monthly cost for managed database."""
    engine_str = engine.value if isinstance(engine, DatabaseEngine) else engine
    size_prices = DO_DATABASE_PRICES.get(size, {})
    return size_prices.get(engine_str, 15.0) * num_nodes


def calculate_kubernetes_cost(
    node_pools: list[dict[str, Any]],
    is_first_cluster: bool = True,  # Kept for backward compatibility (no longer affects cost)
    has_ha: bool = False,
) -> float:
    """Calculate monthly cost for Kubernetes cluster.

    Note: DigitalOcean K8s control plane is FREE for all clusters.
    Only HA add-on costs extra ($40/mo).
    """
    ha_cost = DO_KUBERNETES_HA_ADDON if has_ha else 0.0
    node_cost = sum(
        calculate_droplet_cost(pool.get("size", "s-2vcpu-4gb"), pool.get("count", 1)) for pool in node_pools
    )
    return ha_cost + node_cost


def calculate_load_balancer_cost(size: LoadBalancerSize | str) -> float:
    """Calculate monthly cost for load balancer."""
    size_str = size.value if isinstance(size, LoadBalancerSize) else size
    return DO_LOAD_BALANCER_PRICES.get(size_str, 12.0)


def calculate_spaces_cost(storage_gb: float = 250, transfer_gb: float = 0) -> float:
    """Calculate monthly cost for Spaces bucket."""
    storage_overage = max(0, storage_gb - 250) * DO_SPACES_OVERAGE_PER_GB
    transfer_overage = max(0, transfer_gb - 1024) * DO_SPACES_TRANSFER_PER_GB
    return DO_SPACES_BASE_PRICE + storage_overage + transfer_overage


def calculate_block_volume_cost(size_gb: int) -> float:
    """Calculate monthly cost for block storage volume."""
    return size_gb * DO_BLOCK_VOLUME_PRICE_PER_GB


def calculate_registry_cost(tier: RegistryTier | str) -> float:
    """Calculate monthly cost for container registry."""
    tier_str = tier.value if isinstance(tier, RegistryTier) else tier
    return DO_REGISTRY_PRICES.get(tier_str, 5.0)


def calculate_resource_cost(resource_type: str, spec: dict[str, Any]) -> float:
    """Calculate monthly cost for any resource type."""
    calculators = {
        "droplet": lambda s: calculate_droplet_cost(s.get("size", "s-1vcpu-1gb")),
        "database": lambda s: calculate_database_cost(
            s.get("size", "db-s-1vcpu-1gb"), s.get("engine", "pg"), s.get("num_nodes", 1)
        ),
        "kubernetes_cluster": lambda s: calculate_kubernetes_cost(
            s.get("node_pools", [{"size": "s-2vcpu-4gb", "count": 1}])
        ),
        "load_balancer": lambda s: calculate_load_balancer_cost(s.get("size", "lb-small")),
        "spaces_bucket": lambda _: DO_SPACES_BASE_PRICE,
        "block_volume": lambda s: calculate_block_volume_cost(s.get("size_gigabytes", 10)),
        "container_registry": lambda s: calculate_registry_cost(s.get("subscription_tier", "basic")),
        "reserved_ip": lambda _: DO_RESERVED_IP_PRICE,
        "app_platform": lambda s: DO_APP_PLATFORM_PRICES.get(s.get("instance_size", "basic-xs"), 5.0),
    }
    calculator = calculators.get(resource_type)
    return calculator(spec) if calculator else 0.0


def calculate_proposal_total_cost(resources: list[dict[str, Any]]) -> dict[str, float]:
    """Calculate total cost breakdown for a proposal."""
    breakdown: dict[str, float] = {
        "compute": 0.0,
        "database": 0.0,
        "kubernetes": 0.0,
        "networking": 0.0,
        "storage": 0.0,
        "monitoring": 0.0,
        "total": 0.0,
    }

    for resource in resources:
        resource_type = resource.get("type", "")
        cost = calculate_resource_cost(resource_type, resource.get("spec", {}))
        category = RESOURCE_CATEGORIES.get(resource_type, "compute")
        breakdown[category] += cost
        breakdown["total"] += cost

    return {key: round(value, 2) for key, value in breakdown.items()}


async def calculate_proposal_total_cost_live(
    resources: list[dict[str, Any]],
    api_token: str | None = None,
) -> PricingResult:
    """Calculate total cost breakdown for a proposal with live pricing.

    Uses DO API for Droplet pricing when available, falls back to hardcoded
    for all other resource types (databases, etc. don't have API pricing).

    Supported resource types:
    - droplet: Live API pricing
    - kubernetes_cluster: Live API pricing for nodes + control plane cost
    - app_platform: Hardcoded pricing with instance count support
    - database: Hardcoded pricing with node count support
    - load_balancer, spaces_bucket, block_volume, container_registry, reserved_ip: Hardcoded

    Args:
        resources: List of resource specifications
        api_token: Optional DO API token for live pricing

    Returns:
        PricingResult with breakdown and source information
    """
    from src.services.pricing_service import DOPricingService

    breakdown: dict[str, float] = {
        "compute": 0.0,
        "database": 0.0,
        "kubernetes": 0.0,
        "networking": 0.0,
        "storage": 0.0,
        "monitoring": 0.0,
    }

    service = DOPricingService(api_token=api_token)
    has_live_pricing = False

    for resource in resources:
        resource_type = resource.get("type", "")
        spec = resource.get("spec", {})
        category = RESOURCE_CATEGORIES.get(resource_type, "compute")

        # Droplet: Live API pricing
        if resource_type == "droplet":
            size = spec.get("size", "s-1vcpu-1gb")
            count = spec.get("count", 1)
            try:
                result = await service.get_droplet_price(size)
                cost = result.price * count
                if result.source in ("live_api", "cached_api"):
                    has_live_pricing = True
            except Exception:
                cost = DO_DROPLET_PRICES.get(size, 6.0) * count

        # Kubernetes: Live API pricing for nodes (control plane is free on DO)
        elif resource_type == "kubernetes_cluster":
            node_pools = spec.get("node_pools", [{"size": "s-2vcpu-4gb", "count": 1}])
            has_ha = spec.get("ha", False)
            cost = 0.0

            # HA control plane is optional $40/mo add-on (control plane itself is free)
            if has_ha:
                cost += DO_KUBERNETES_HA_ADDON

            # Node pool costs
            for pool in node_pools:
                pool_size = pool.get("size", "s-2vcpu-4gb")
                pool_count = pool.get("count", 1)
                try:
                    result = await service.get_droplet_price(pool_size)
                    cost += result.price * pool_count
                    if result.source in ("live_api", "cached_api"):
                        has_live_pricing = True
                except Exception:
                    cost += DO_DROPLET_PRICES.get(pool_size, 24.0) * pool_count

        # App Platform: Hardcoded pricing with instance count
        elif resource_type == "app_platform":
            instance_size = spec.get("instance_size", "basic-xs")
            instance_count = spec.get("instance_count", 1)
            base_price = DO_APP_PLATFORM_PRICES.get(instance_size, 5.0)
            cost = base_price * instance_count

        # Database: Hardcoded pricing with node count
        elif resource_type == "database":
            size = spec.get("size", "db-s-1vcpu-1gb")
            engine = spec.get("engine", "pg")
            num_nodes = spec.get("num_nodes", 1)
            cost = calculate_database_cost(size, engine, num_nodes)

        # All other resources use standard hardcoded pricing
        else:
            cost = calculate_resource_cost(resource_type, spec)

        breakdown[category] += cost

    total = sum(breakdown.values())

    return PricingResult(
        monthly=total,
        hourly=total / 730,
        source="live_api" if has_live_pricing else "hardcoded",
        breakdown=breakdown,
    )
