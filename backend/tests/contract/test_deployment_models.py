"""
Contract tests for deployment model schemas.
Tests shared models (ResourceSpec, DetailedResourceSpec, EnvironmentVariable)
and enums (ScalingTier, ProjectType, CloudProvider) used across the architecture.
"""

import pytest
from pydantic import ValidationError

from src.models.cloud_provider import CloudProvider
from src.models.deployment_intent import (
    TIER_SPECS,
    DetailedResourceSpec,
    EnvironmentVariable,
    ResourceSpec,
    ResourceType,
    ScalingTier,
)
from src.models.project_type import ProjectType


class TestResourceSpec:
    """Test ResourceSpec schema validation."""

    def test_valid_resource_spec(self) -> None:
        """Valid ResourceSpec should pass validation."""
        spec = ResourceSpec(
            cpu="2 vCPU",
            memory="1024 MB",
            storage="20 GB",
        )

        assert spec.cpu == "2 vCPU"
        assert spec.memory == "1024 MB"
        assert spec.storage == "20 GB"

    def test_resource_spec_defaults(self) -> None:
        """ResourceSpec should have sensible defaults."""
        spec = ResourceSpec()

        assert spec.cpu == "1 vCPU"
        assert spec.memory == "512 MB"
        assert spec.storage == "10 GB"


class TestDetailedResourceSpec:
    """Test DetailedResourceSpec schema validation (for provisioning)."""

    def test_valid_detailed_resource_spec(self) -> None:
        """Valid DetailedResourceSpec should pass validation."""
        spec = DetailedResourceSpec(
            type=ResourceType.APP_PLATFORM,
            name="web-service",
            tier=ScalingTier.PROFESSIONAL,
            region="sfo1",
            replicas=2,
            memory_mb=1024,
            cpu_count=1,
        )

        assert spec.type == ResourceType.APP_PLATFORM
        assert spec.tier == ScalingTier.PROFESSIONAL
        assert spec.replicas == 2

    def test_detailed_resource_spec_defaults(self) -> None:
        """DetailedResourceSpec should have sensible defaults."""
        spec = DetailedResourceSpec(type=ResourceType.APP_PLATFORM, name="web")

        assert spec.tier == ScalingTier.BASIC
        assert spec.region == "nyc1"
        assert spec.replicas == 1
        assert spec.memory_mb == 512
        assert spec.cpu_count == 1

    def test_detailed_resource_spec_invalid_replicas(self) -> None:
        """Replicas outside valid range should fail."""
        with pytest.raises(ValidationError):
            DetailedResourceSpec(
                type=ResourceType.APP_PLATFORM,
                name="web",
                replicas=0,  # Must be >= 1
            )

        with pytest.raises(ValidationError):
            DetailedResourceSpec(
                type=ResourceType.APP_PLATFORM,
                name="web",
                replicas=100,  # Must be <= 10
            )


class TestEnvironmentVariable:
    """Test EnvironmentVariable schema validation."""

    def test_valid_environment_variable(self) -> None:
        """Valid EnvironmentVariable should pass validation."""
        env_var = EnvironmentVariable(
            name="DATABASE_URL",
            value="postgres://localhost:5432/db",
            is_secret=True,
            required=True,
        )

        assert env_var.name == "DATABASE_URL"
        assert env_var.is_secret is True

    def test_environment_variable_without_value(self) -> None:
        """EnvironmentVariable without value (user must provide) should be valid."""
        env_var = EnvironmentVariable(
            name="API_KEY",
            value=None,
            is_secret=True,
            required=True,
        )

        assert env_var.value is None
        assert env_var.required is True

    def test_environment_variable_empty_name_invalid(self) -> None:
        """Empty variable name should be invalid."""
        with pytest.raises(ValidationError):
            EnvironmentVariable(name="", value="test")


class TestScalingTiers:
    """Test scaling tier specifications."""

    def test_tier_specs_defined(self) -> None:
        """All tiers should have specifications defined."""
        assert ScalingTier.BASIC in TIER_SPECS
        assert ScalingTier.PROFESSIONAL in TIER_SPECS
        assert ScalingTier.PRODUCTION in TIER_SPECS

    def test_basic_tier_specs(self) -> None:
        """Basic tier should have correct specifications."""
        specs = TIER_SPECS[ScalingTier.BASIC]
        assert specs["memory_mb"] == 512
        assert specs["cpu_count"] == 1
        assert specs["replicas"] == 1

    def test_production_tier_specs(self) -> None:
        """Production tier should have higher resources."""
        basic = TIER_SPECS[ScalingTier.BASIC]
        prod = TIER_SPECS[ScalingTier.PRODUCTION]

        assert prod["memory_mb"] > basic["memory_mb"]
        assert prod["replicas"] > basic["replicas"]


class TestProjectTypes:
    """Test project type enumeration."""

    def test_all_project_types_defined(self) -> None:
        """All expected project types should be defined."""
        expected_types = ["nextjs", "react", "static", "python_api", "go_api", "docker", "node_api"]

        for type_name in expected_types:
            assert hasattr(ProjectType, type_name.upper())

    def test_project_type_values(self) -> None:
        """Project type enum values should match expected strings."""
        assert ProjectType.NEXTJS.value == "nextjs"
        assert ProjectType.REACT.value == "react"
        assert ProjectType.STATIC.value == "static"


class TestCloudProviders:
    """Test cloud provider enumeration."""

    def test_supported_providers(self) -> None:
        """Should support major cloud providers."""
        assert CloudProvider.DIGITALOCEAN.value == "digitalocean"
        assert CloudProvider.CLOUDFLARE.value == "cloudflare"
        assert CloudProvider.AWS.value == "aws"
        assert CloudProvider.GCP.value == "gcp"
        assert CloudProvider.AZURE.value == "azure"

    def test_provider_count(self) -> None:
        """Should have 5 cloud providers defined."""
        providers = list(CloudProvider)
        assert len(providers) == 5
