"""Unit tests for DigitalOcean pricing calculations."""

from src.models.deployment_intent import ScalingTier
from src.services.pricing.do_pricing import (
    DO_APP_PLATFORM_PRICES,
    DO_BLOCK_VOLUME_PRICE_PER_GB,
    DO_DROPLET_PRICES,
    DO_RESERVED_IP_PRICE,
    DO_SPACES_BASE_PRICE,
    TIER_TO_INSTANCE_SIZE,
    DatabaseEngine,
    LoadBalancerSize,
    RegistryTier,
    calculate_block_volume_cost,
    calculate_database_cost,
    calculate_droplet_cost,
    calculate_kubernetes_cost,
    calculate_load_balancer_cost,
    calculate_proposal_total_cost,
    calculate_registry_cost,
    calculate_resource_cost,
    calculate_spaces_cost,
)


class TestDropletPricing:
    """Test droplet cost calculations."""

    def test_calculate_basic_droplet(self) -> None:
        """Test basic droplet pricing."""
        cost = calculate_droplet_cost("s-1vcpu-1gb")
        assert cost == 6.0

    def test_calculate_premium_droplet(self) -> None:
        """Test premium droplet pricing."""
        cost = calculate_droplet_cost("g-4vcpu-16gb")
        assert cost == 126.0

    def test_calculate_multiple_droplets(self) -> None:
        """Test pricing for multiple droplets."""
        cost = calculate_droplet_cost("s-1vcpu-1gb", count=3)
        assert cost == 18.0

    def test_calculate_unknown_size_uses_default(self) -> None:
        """Test unknown size falls back to default."""
        cost = calculate_droplet_cost("unknown-size")
        assert cost == 6.0  # Default price

    def test_droplet_prices_exist(self) -> None:
        """Test common droplet sizes have prices."""
        common_sizes = ["s-1vcpu-1gb", "s-2vcpu-4gb", "s-4vcpu-8gb", "g-2vcpu-8gb"]
        for size in common_sizes:
            assert size in DO_DROPLET_PRICES


class TestDatabasePricing:
    """Test database cost calculations."""

    def test_calculate_postgres_cost(self) -> None:
        """Test PostgreSQL database pricing."""
        cost = calculate_database_cost("db-s-1vcpu-1gb", "pg")
        assert cost == 15.0

    def test_calculate_mysql_cost(self) -> None:
        """Test MySQL database pricing."""
        cost = calculate_database_cost("db-s-1vcpu-1gb", "mysql")
        assert cost == 15.0

    def test_calculate_redis_cost(self) -> None:
        """Test Redis database pricing."""
        cost = calculate_database_cost("db-s-1vcpu-1gb", "redis")
        assert cost == 15.0

    def test_calculate_mongodb_cost(self) -> None:
        """Test MongoDB database pricing."""
        cost = calculate_database_cost("db-s-2vcpu-4gb", "mongodb")
        assert cost == 60.0

    def test_calculate_kafka_cost(self) -> None:
        """Test Kafka database pricing."""
        cost = calculate_database_cost("db-s-2vcpu-4gb", "kafka")
        assert cost == 100.0

    def test_calculate_opensearch_cost(self) -> None:
        """Test OpenSearch database pricing."""
        cost = calculate_database_cost("db-s-2vcpu-4gb", "opensearch")
        assert cost == 80.0

    def test_calculate_with_database_engine_enum(self) -> None:
        """Test database pricing with DatabaseEngine enum."""
        cost = calculate_database_cost("db-s-1vcpu-1gb", DatabaseEngine.POSTGRES)
        assert cost == 15.0

    def test_calculate_ha_database(self) -> None:
        """Test database with multiple nodes for HA."""
        cost = calculate_database_cost("db-s-1vcpu-1gb", "pg", num_nodes=3)
        assert cost == 45.0  # 15 * 3

    def test_unknown_size_uses_default(self) -> None:
        """Test unknown size falls back to default."""
        cost = calculate_database_cost("unknown-size", "pg")
        assert cost == 15.0


class TestKubernetesPricing:
    """Test Kubernetes cost calculations."""

    def test_calculate_first_cluster(self) -> None:
        """Test first cluster has free control plane."""
        cost = calculate_kubernetes_cost(
            [{"size": "s-2vcpu-4gb", "count": 1}],
            is_first_cluster=True,
        )
        # Just node cost, no control plane
        assert cost == 24.0

    def test_calculate_additional_cluster(self) -> None:
        """Test additional clusters have no extra control plane cost on DigitalOcean.

        Note: Unlike AWS EKS ($72/cluster), DigitalOcean K8s control plane is free.
        """
        cost = calculate_kubernetes_cost(
            [{"size": "s-2vcpu-4gb", "count": 1}],
            is_first_cluster=False,
        )
        # Just node cost - DO control plane is free for all clusters
        assert cost == 24.0

    def test_calculate_multi_node_pool(self) -> None:
        """Test cluster with multiple node pools."""
        cost = calculate_kubernetes_cost(
            [
                {"size": "s-2vcpu-4gb", "count": 3},  # 24 * 3 = 72
                {"size": "c-4", "count": 2},  # 84 * 2 = 168
            ],
            is_first_cluster=True,
        )
        assert cost == 240.0

    def test_calculate_empty_pools_uses_default(self) -> None:
        """Test empty node pools list."""
        cost = calculate_kubernetes_cost([], is_first_cluster=True)
        assert cost == 0.0


class TestLoadBalancerPricing:
    """Test load balancer cost calculations."""

    def test_calculate_small_lb(self) -> None:
        """Test small load balancer pricing."""
        cost = calculate_load_balancer_cost("lb-small")
        assert cost == 12.0

    def test_calculate_medium_lb(self) -> None:
        """Test medium load balancer pricing."""
        cost = calculate_load_balancer_cost("lb-medium")
        assert cost == 36.0

    def test_calculate_large_lb(self) -> None:
        """Test large load balancer pricing."""
        cost = calculate_load_balancer_cost("lb-large")
        assert cost == 72.0

    def test_calculate_with_enum(self) -> None:
        """Test load balancer with LoadBalancerSize enum."""
        cost = calculate_load_balancer_cost(LoadBalancerSize.MEDIUM)
        assert cost == 36.0

    def test_unknown_size_uses_default(self) -> None:
        """Test unknown size falls back to small."""
        cost = calculate_load_balancer_cost("unknown")
        assert cost == 12.0


class TestStoragePricing:
    """Test storage cost calculations."""

    def test_calculate_spaces_base_cost(self) -> None:
        """Test Spaces base cost."""
        cost = calculate_spaces_cost()
        assert cost == DO_SPACES_BASE_PRICE

    def test_calculate_spaces_with_overage(self) -> None:
        """Test Spaces with storage overage."""
        cost = calculate_spaces_cost(storage_gb=500)  # 250 over included
        # Base $5 + 250 * $0.02 = $10
        assert cost == 10.0

    def test_calculate_spaces_with_transfer(self) -> None:
        """Test Spaces with transfer overage."""
        cost = calculate_spaces_cost(transfer_gb=2048)  # 1024 over included
        # Base $5 + 1024 * $0.01 = $15.24
        assert cost == 15.24

    def test_calculate_block_volume_cost(self) -> None:
        """Test block volume pricing."""
        cost = calculate_block_volume_cost(100)
        assert cost == 100 * DO_BLOCK_VOLUME_PRICE_PER_GB

    def test_calculate_registry_cost_basic(self) -> None:
        """Test basic registry tier pricing."""
        cost = calculate_registry_cost("basic")
        assert cost == 5.0

    def test_calculate_registry_cost_starter(self) -> None:
        """Test starter registry tier pricing."""
        cost = calculate_registry_cost("starter")
        assert cost == 0.0

    def test_calculate_registry_cost_professional(self) -> None:
        """Test professional registry tier pricing."""
        cost = calculate_registry_cost("professional")
        assert cost == 20.0

    def test_calculate_registry_with_enum(self) -> None:
        """Test registry with RegistryTier enum."""
        cost = calculate_registry_cost(RegistryTier.PROFESSIONAL)
        assert cost == 20.0


class TestResourceCostCalculation:
    """Test generic resource cost calculation."""

    def test_calculate_droplet_resource(self) -> None:
        """Test droplet resource cost."""
        cost = calculate_resource_cost("droplet", {"size": "s-2vcpu-4gb"})
        assert cost == 24.0

    def test_calculate_database_resource(self) -> None:
        """Test database resource cost."""
        cost = calculate_resource_cost(
            "database",
            {"size": "db-s-1vcpu-2gb", "engine": "pg", "num_nodes": 1},
        )
        assert cost == 30.0

    def test_calculate_kubernetes_resource(self) -> None:
        """Test Kubernetes resource cost."""
        cost = calculate_resource_cost(
            "kubernetes_cluster",
            {"node_pools": [{"size": "s-2vcpu-4gb", "count": 2}]},
        )
        assert cost == 48.0

    def test_calculate_load_balancer_resource(self) -> None:
        """Test load balancer resource cost."""
        cost = calculate_resource_cost("load_balancer", {"size": "lb-medium"})
        assert cost == 36.0

    def test_calculate_spaces_resource(self) -> None:
        """Test Spaces bucket resource cost."""
        cost = calculate_resource_cost("spaces_bucket", {})
        assert cost == DO_SPACES_BASE_PRICE

    def test_calculate_block_volume_resource(self) -> None:
        """Test block volume resource cost."""
        cost = calculate_resource_cost("block_volume", {"size_gigabytes": 50})
        assert cost == 5.0

    def test_calculate_registry_resource(self) -> None:
        """Test registry resource cost."""
        cost = calculate_resource_cost(
            "container_registry",
            {"subscription_tier": "professional"},
        )
        assert cost == 20.0

    def test_calculate_reserved_ip_resource(self) -> None:
        """Test reserved IP resource cost."""
        cost = calculate_resource_cost("reserved_ip", {})
        assert cost == DO_RESERVED_IP_PRICE

    def test_calculate_free_resources(self) -> None:
        """Test free resources return 0."""
        free_types = ["vpc", "firewall", "domain", "dns_record"]
        for resource_type in free_types:
            cost = calculate_resource_cost(resource_type, {})
            assert cost == 0.0

    def test_calculate_monitoring_resources(self) -> None:
        """Test monitoring resources are free."""
        monitoring_types = ["uptime_check", "monitor_alert"]
        for resource_type in monitoring_types:
            cost = calculate_resource_cost(resource_type, {})
            assert cost == 0.0


class TestProposalTotalCost:
    """Test proposal total cost calculation."""

    def test_calculate_empty_proposal(self) -> None:
        """Test empty proposal."""
        breakdown = calculate_proposal_total_cost([])
        assert breakdown["total"] == 0.0

    def test_calculate_simple_proposal(self) -> None:
        """Test simple proposal with one droplet."""
        resources = [
            {"type": "droplet", "spec": {"size": "s-1vcpu-1gb"}},
        ]
        breakdown = calculate_proposal_total_cost(resources)
        assert breakdown["compute"] == 6.0
        assert breakdown["total"] == 6.0

    def test_calculate_complex_proposal(self) -> None:
        """Test complex proposal with multiple resources."""
        resources = [
            {"type": "droplet", "spec": {"size": "s-2vcpu-4gb"}},  # $24
            {"type": "database", "spec": {"size": "db-s-1vcpu-1gb", "engine": "pg"}},  # $15
            {"type": "load_balancer", "spec": {"size": "lb-small"}},  # $12
            {"type": "vpc", "spec": {}},  # $0
            {"type": "spaces_bucket", "spec": {}},  # $5
        ]
        breakdown = calculate_proposal_total_cost(resources)

        assert breakdown["compute"] == 24.0
        assert breakdown["database"] == 15.0
        assert breakdown["networking"] == 12.0
        assert breakdown["storage"] == 5.0
        assert breakdown["total"] == 56.0

    def test_cost_categories(self) -> None:
        """Test cost categories are properly populated."""
        resources = [
            {"type": "droplet", "spec": {"size": "s-1vcpu-1gb"}},
            {"type": "database", "spec": {"size": "db-s-1vcpu-1gb", "engine": "pg"}},
            {"type": "kubernetes_cluster", "spec": {"node_pools": []}},
            {"type": "load_balancer", "spec": {"size": "lb-small"}},
            {"type": "spaces_bucket", "spec": {}},
            {"type": "uptime_check", "spec": {}},
        ]
        breakdown = calculate_proposal_total_cost(resources)

        # Verify all categories exist
        assert "compute" in breakdown
        assert "database" in breakdown
        assert "kubernetes" in breakdown
        assert "networking" in breakdown
        assert "storage" in breakdown
        assert "monitoring" in breakdown
        assert "total" in breakdown

    def test_values_are_rounded(self) -> None:
        """Test values are rounded to 2 decimal places."""
        resources = [
            {"type": "spaces_bucket", "spec": {}},  # $5
        ]
        breakdown = calculate_proposal_total_cost(resources)

        for value in breakdown.values():
            # Check value has at most 2 decimal places
            assert value == round(value, 2)


class TestPricingConsistency:
    """Test that pricing tier mappings are consistent with instance size prices."""

    def test_tier_to_instance_size_has_all_tiers(self) -> None:
        """Ensure all ScalingTier values are mapped."""
        for tier in ScalingTier:
            assert tier in TIER_TO_INSTANCE_SIZE, f"Missing mapping for tier: {tier}"

    def test_all_instance_sizes_have_prices(self) -> None:
        """Ensure all instance sizes in TIER_TO_INSTANCE_SIZE have prices."""
        for tier, instance_size in TIER_TO_INSTANCE_SIZE.items():
            assert instance_size in DO_APP_PLATFORM_PRICES, f"Missing price for {instance_size} (tier: {tier})"

    def test_instance_size_prices_are_positive(self) -> None:
        """Ensure prices are non-negative."""
        for _tier, instance_size in TIER_TO_INSTANCE_SIZE.items():
            price = DO_APP_PLATFORM_PRICES.get(instance_size)
            assert price is not None, f"Missing price for {instance_size}"
            assert price >= 0, f"Negative price for {instance_size}: {price}"

    def test_tier_ordering_matches_pricing(self) -> None:
        """Ensure tier ordering is consistent with pricing (higher tier = more expensive)."""
        tier_order = [
            ScalingTier.FREE,
            ScalingTier.STARTER,
            ScalingTier.BASIC,
            ScalingTier.PROFESSIONAL,
            ScalingTier.PRODUCTION,
            ScalingTier.ENTERPRISE,
        ]

        prices = []
        for tier in tier_order:
            instance_size = TIER_TO_INSTANCE_SIZE.get(tier)
            if instance_size:
                price = DO_APP_PLATFORM_PRICES.get(instance_size, 0)
                prices.append(price)

        # Verify prices are non-decreasing (each tier >= previous tier)
        for i in range(1, len(prices)):
            assert prices[i] >= prices[i - 1], (
                f"Tier {tier_order[i]} (${prices[i]}) should not be cheaper than "
                f"tier {tier_order[i - 1]} (${prices[i - 1]})"
            )
