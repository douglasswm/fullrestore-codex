"""
Cloud provider enum and utilities.

Extracted from deployment_intent.py to avoid triggering deprecation warnings
when importing CloudProvider in new architecture code.
"""

from enum import Enum


class CloudProvider(str, Enum):
    """Supported cloud providers."""

    DIGITALOCEAN = "digitalocean"
    CLOUDFLARE = "cloudflare"
    AWS = "aws"
    GCP = "gcp"
    AZURE = "azure"


# Default regions by provider
DEFAULT_REGIONS: dict[CloudProvider, str] = {
    CloudProvider.DIGITALOCEAN: "nyc1",
    CloudProvider.CLOUDFLARE: "auto",
    CloudProvider.AWS: "us-east-1",
    CloudProvider.GCP: "us-central1",
    CloudProvider.AZURE: "eastus",
}


def get_default_region(provider: CloudProvider) -> str:
    """Get the default region for a cloud provider.

    Args:
        provider: Cloud provider enum

    Returns:
        Default region string for the provider
    """
    return DEFAULT_REGIONS.get(provider, "us-east-1")
