"""Tests for provider_utils module.

Tests the CloudProvider to ProviderType conversion utility used for
credential lookup when deploying.
"""

from src.models.cloud_provider import CloudProvider
from src.models.provider import ProviderType
from src.utils.provider_utils import (
    CLOUD_TO_PROVIDER,
    cloud_provider_to_provider_type,
)


class TestCloudProviderToProviderType:
    """Tests for cloud_provider_to_provider_type conversion."""

    def test_digitalocean_conversion(self):
        """Test DigitalOcean provider conversion."""
        result = cloud_provider_to_provider_type(CloudProvider.DIGITALOCEAN)
        assert result == ProviderType.DIGITALOCEAN

    def test_cloudflare_conversion(self):
        """Test Cloudflare provider conversion."""
        result = cloud_provider_to_provider_type(CloudProvider.CLOUDFLARE)
        assert result == ProviderType.CLOUDFLARE

    def test_aws_returns_none(self):
        """Test AWS returns None (not yet supported)."""
        result = cloud_provider_to_provider_type(CloudProvider.AWS)
        assert result is None

    def test_gcp_returns_none(self):
        """Test GCP returns None (not yet supported)."""
        result = cloud_provider_to_provider_type(CloudProvider.GCP)
        assert result is None

    def test_azure_returns_none(self):
        """Test Azure returns None (not yet supported)."""
        result = cloud_provider_to_provider_type(CloudProvider.AZURE)
        assert result is None

    def test_all_cloud_providers_have_mapping(self):
        """Test that all CloudProvider enum values have a mapping entry."""
        for cloud_provider in CloudProvider:
            assert cloud_provider in CLOUD_TO_PROVIDER, (
                f"CloudProvider.{cloud_provider.name} is missing from CLOUD_TO_PROVIDER mapping"
            )

    def test_supported_providers_return_valid_type(self):
        """Test that supported providers return valid ProviderType enum."""
        supported = [CloudProvider.DIGITALOCEAN, CloudProvider.CLOUDFLARE]
        for provider in supported:
            result = cloud_provider_to_provider_type(provider)
            assert result is not None
            assert isinstance(result, ProviderType)

    def test_unsupported_providers_return_none(self):
        """Test that unsupported providers return None."""
        unsupported = [CloudProvider.AWS, CloudProvider.GCP, CloudProvider.AZURE]
        for provider in unsupported:
            result = cloud_provider_to_provider_type(provider)
            assert result is None, f"Expected None for {provider.name}"

    def test_mapping_consistency(self):
        """Test that mapping values are consistent with enum names."""
        # Supported providers should map to same-named ProviderType
        assert CLOUD_TO_PROVIDER[CloudProvider.DIGITALOCEAN] == ProviderType.DIGITALOCEAN
        assert CLOUD_TO_PROVIDER[CloudProvider.CLOUDFLARE] == ProviderType.CLOUDFLARE

    def test_provider_type_values_match(self):
        """Test that the string values of enums match where supported."""
        # This ensures the credential lookup will work correctly
        assert CloudProvider.DIGITALOCEAN.value == ProviderType.DIGITALOCEAN.value
        assert CloudProvider.CLOUDFLARE.value == ProviderType.CLOUDFLARE.value


class TestSecurityScanStatus:
    """Tests for SecurityScanStatus enum used in deployment records."""

    def test_security_scan_status_values(self):
        """Test SecurityScanStatus enum has expected values."""
        from src.models.deployment import SecurityScanStatus

        assert SecurityScanStatus.PASSED.value == "passed"
        assert SecurityScanStatus.WARNING.value == "warning"
        assert SecurityScanStatus.ERROR.value == "error"
        assert SecurityScanStatus.UNAVAILABLE.value == "unavailable"

    def test_security_scan_status_string_comparison(self):
        """Test that SecurityScanStatus values can be compared with strings."""
        from src.models.deployment import SecurityScanStatus

        # This is how the worker stores the status
        status = SecurityScanStatus.PASSED.value
        assert status == "passed"
        assert status != "warning"
