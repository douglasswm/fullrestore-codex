"""Utility functions for provider type conversions.

Addresses the type mismatch between CloudProvider (deployment intent)
and ProviderType (credential storage) enums.
"""

from src.models.cloud_provider import CloudProvider
from src.models.provider import ProviderType

# Mapping from CloudProvider to ProviderType
# Note: AWS, GCP, AZURE don't have credential storage yet
CLOUD_TO_PROVIDER: dict[CloudProvider, ProviderType | None] = {
    CloudProvider.DIGITALOCEAN: ProviderType.DIGITALOCEAN,
    CloudProvider.CLOUDFLARE: ProviderType.CLOUDFLARE,
    CloudProvider.AWS: None,  # Not yet supported
    CloudProvider.GCP: None,  # Not yet supported
    CloudProvider.AZURE: None,  # Not yet supported
}


def cloud_provider_to_provider_type(cloud_provider: CloudProvider) -> ProviderType | None:
    """Convert CloudProvider enum to ProviderType enum.

    CloudProvider is used in DeploymentIntent (deployment targets).
    ProviderType is used in credential storage (provider_credentials table).

    Args:
        cloud_provider: CloudProvider enum value

    Returns:
        ProviderType if mapping exists, None otherwise (for unsupported providers)
    """
    return CLOUD_TO_PROVIDER.get(cloud_provider)
