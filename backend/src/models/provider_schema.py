"""
Provider schema models for dynamic UI generation.

These models define the credential field schemas that the frontend uses
to render provider-specific configuration forms dynamically, instead of
hardcoding forms per provider.
"""

from typing import Literal

from pydantic import BaseModel, Field


class FieldValidation(BaseModel):
    """Validation rules for a credential field."""

    pattern: str | None = Field(default=None, description="Regex pattern for validation")
    min_length: int | None = Field(default=None, description="Minimum input length")
    max_length: int | None = Field(default=None, description="Maximum input length")
    error_message: str | None = Field(default=None, description="Custom error message on validation failure")


class SelectOption(BaseModel):
    """Option for select-type fields."""

    value: str
    label: str


class CredentialFieldSchema(BaseModel):
    """Schema for a single credential field."""

    key: str = Field(..., description="Field identifier used as form key")
    label: str = Field(..., description="Display label for the field")
    type: Literal["text", "password", "textarea", "select"] = Field(..., description="Input type")
    placeholder: str | None = Field(default=None, description="Placeholder text")
    help_url: str | None = Field(default=None, description="URL to documentation for this field")
    required: bool = Field(default=True, description="Whether the field is required")
    options: list[SelectOption] | None = Field(default=None, description="Options for select-type fields")
    validation: FieldValidation | None = Field(default=None, description="Client-side validation rules")


class ProviderSchemaResponse(BaseModel):
    """Complete provider schema for frontend UI generation."""

    provider: str = Field(..., description="Provider identifier (e.g., 'digitalocean')")
    display_name: str = Field(..., description="Human-readable provider name")
    description: str = Field(..., description="Short description of the provider")
    icon: str = Field(..., description="Icon identifier mapped to frontend component")
    docs_url: str = Field(..., description="Link to provider documentation")
    status: Literal["available", "coming_soon", "beta"] = Field(..., description="Provider availability status")
    credential_fields: list[CredentialFieldSchema] = Field(
        ..., description="Fields required to configure this provider"
    )
    supported_regions: list[str] = Field(default_factory=list, description="Available deployment regions")
    default_region: str = Field(..., description="Default region for deployments")
