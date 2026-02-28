"""Container Registry Pydantic models.

Supports DigitalOcean Container Registry and other registries for
storing Docker images built for Droplet deployments.
"""

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr


class RegistryType(str, Enum):
    """Supported container registry types."""

    DO_REGISTRY = "do_registry"  # DigitalOcean Container Registry
    DOCKER_HUB = "docker_hub"  # Docker Hub


class RegistryConfig(BaseModel):
    """Configuration for a container registry.

    Used to push Docker images built by ImageBuildService.
    """

    type: RegistryType = Field(..., description="Registry type")
    url: str = Field(
        ...,
        description="Registry URL (e.g., registry.digitalocean.com/myrepo)",
    )
    username: str = Field(
        ...,
        description="Registry username (for DO: any value)",
    )
    password: SecretStr = Field(
        ...,
        description="Registry password/token (for DO: API token)",
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "type": "do_registry",
                "url": "registry.digitalocean.com/my-registry",
                "username": "oauth2accesstoken",
                "password": "dop_v1_xxxxx",
            }
        }
    }


class DORegistryConfig(BaseModel):
    """DigitalOcean Container Registry specific configuration.

    DO Registry uses the DO API token for authentication.
    The registry name is created via DO API or console.
    """

    registry_name: str = Field(
        ...,
        min_length=1,
        max_length=63,
        description="Name of the DO Container Registry",
    )
    region: str = Field(
        default="nyc3",
        description="Region for the registry",
    )

    @property
    def registry_url(self) -> str:
        """Get the full registry URL."""
        return f"registry.digitalocean.com/{self.registry_name}"

    def to_registry_config(self, do_token: str) -> RegistryConfig:
        """Convert to generic RegistryConfig.

        Args:
            do_token: DigitalOcean API token

        Returns:
            RegistryConfig for use with ImageBuildService
        """
        return RegistryConfig(
            type=RegistryType.DO_REGISTRY,
            url=self.registry_url,
            username="oauth2accesstoken",  # DO uses this as username
            password=SecretStr(do_token),
        )


class RegistryCredential(BaseModel):
    """Stored registry credential for a user."""

    id: UUID = Field(..., description="Unique credential identifier")
    user_id: UUID = Field(..., description="Owner user ID")
    registry_type: RegistryType = Field(..., description="Registry type")
    registry_name: str = Field(..., description="Registry name/identifier")
    registry_url: str = Field(..., description="Full registry URL")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    # Token hint for display (last 4 characters)
    token_hint: str | None = Field(
        default=None,
        description="Last 4 characters of token for verification",
    )

    model_config = {"from_attributes": True}


class RegistryCredentialCreate(BaseModel):
    """Request to create/update registry credentials."""

    registry_type: RegistryType = Field(..., description="Registry type")
    registry_name: str = Field(
        ...,
        min_length=1,
        max_length=63,
        description="Registry name",
    )
    token: str = Field(
        ...,
        min_length=1,
        description="API token (will be encrypted)",
    )


class RegistryInfo(BaseModel):
    """Information about a container registry.

    Returned from DO API /v2/registry endpoint.
    """

    name: str = Field(..., description="Registry name")
    storage_usage_bytes: int = Field(
        default=0,
        description="Storage used in bytes",
    )
    storage_usage_bytes_updated_at: datetime | None = Field(
        default=None,
        description="When storage was last calculated",
    )
    subscription_tier: str | None = Field(
        default=None,
        description="Subscription tier (starter, basic, professional)",
    )
    region: str | None = Field(
        default=None,
        description="Registry region",
    )
    created_at: datetime | None = Field(
        default=None,
        description="When registry was created",
    )

    @property
    def storage_usage_mb(self) -> float:
        """Get storage usage in megabytes."""
        return self.storage_usage_bytes / (1024 * 1024)

    @property
    def storage_usage_gb(self) -> float:
        """Get storage usage in gigabytes."""
        return self.storage_usage_bytes / (1024 * 1024 * 1024)


class RegistryRepository(BaseModel):
    """A repository within a container registry."""

    name: str = Field(..., description="Repository name")
    tag_count: int = Field(default=0, description="Number of tags")
    manifest_count: int = Field(default=0, description="Number of manifests")
    latest_tag: str | None = Field(
        default=None,
        description="Most recent tag",
    )


class RegistryListResponse(BaseModel):
    """Response listing registry repositories."""

    repositories: list[RegistryRepository] = Field(
        default_factory=list,
        description="List of repositories",
    )
