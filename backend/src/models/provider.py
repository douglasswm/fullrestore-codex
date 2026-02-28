"""
Cloud Provider Credential Pydantic models.
"""

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field


class ProviderType(str, Enum):
    """Supported cloud providers."""

    DIGITALOCEAN = "digitalocean"
    CLOUDFLARE = "cloudflare"
    DO_REGISTRY = "do_registry"  # DigitalOcean Container Registry


class ProviderCredentialBase(BaseModel):
    """Base provider credential model."""

    provider: ProviderType = Field(..., description="Cloud provider type")


class ProviderCredentialCreate(ProviderCredentialBase):
    """Model for creating/updating provider credentials."""

    token: str = Field(..., min_length=1, description="API token (will be encrypted)")


class ProviderCredentialUpdate(BaseModel):
    """Model for updating provider credentials."""

    token: str = Field(..., min_length=1, description="New API token")


class ProviderCredential(ProviderCredentialBase):
    """Provider credential response (without token)."""

    id: UUID = Field(..., description="Unique credential identifier")
    user_id: UUID = Field(..., description="Owner user ID")
    token_hint: str | None = Field(default=None, description="Last 4 characters of token")
    is_valid: bool = Field(default=True, description="Whether token is still valid")
    validated_at: datetime | None = Field(default=None, description="Last validation timestamp")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    model_config = {"from_attributes": True}


class ProviderCredentialList(BaseModel):
    """List of provider credentials."""

    credentials: list[ProviderCredential]


class ProviderHealth(BaseModel):
    """Provider health status."""

    provider: ProviderType
    is_healthy: bool = Field(..., description="Whether provider is operational")
    status: str = Field(..., description="Status indicator (none, minor, major, critical)")
    message: str = Field(default="", description="Status message from provider")
    last_checked: datetime = Field(..., description="Last health check timestamp")


class ProviderValidationResult(BaseModel):
    """Result of validating provider credentials."""

    is_valid: bool = Field(..., description="Whether credentials are valid")
    provider: ProviderType
    account_info: dict | None = Field(default=None, description="Account details if valid")
    error_message: str | None = Field(default=None, description="Error message if invalid")
