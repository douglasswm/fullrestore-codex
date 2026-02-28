"""
State storage configuration models.
Phase 4: User-Owned State Storage for multi-tenant Terraform state management.
"""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, SecretStr, field_validator


class StateStorageProvider(str, Enum):
    """Supported state storage providers."""

    S3 = "s3"
    GCS = "gcs"
    AZURE_BLOB = "azure_blob"
    MINIO = "minio"


class S3StateStorageConfig(BaseModel):
    """S3-compatible state storage configuration."""

    provider: StateStorageProvider = StateStorageProvider.S3
    bucket: str = Field(..., min_length=3, max_length=63, description="S3 bucket name")
    region: str = Field(default="us-east-1", description="AWS region")
    endpoint_url: str | None = Field(
        default=None,
        description="Custom endpoint URL for S3-compatible storage (MinIO, DigitalOcean Spaces, etc.)",
    )
    access_key_id: SecretStr = Field(..., description="AWS access key ID")
    secret_access_key: SecretStr = Field(..., description="AWS secret access key")
    encrypt: bool = Field(default=True, description="Enable server-side encryption")
    force_path_style: bool = Field(
        default=False,
        description="Use path-style URLs instead of virtual-hosted (required for MinIO)",
    )

    @field_validator("bucket")
    @classmethod
    def validate_bucket_name(cls, v: str) -> str:
        """Validate S3 bucket naming rules."""
        import re

        # S3 bucket naming rules
        if not re.match(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", v):
            raise ValueError("Bucket name must be 3-63 characters, lowercase, and follow S3 naming rules")
        return v


class GCSStateStorageConfig(BaseModel):
    """Google Cloud Storage state configuration."""

    provider: StateStorageProvider = StateStorageProvider.GCS
    bucket: str = Field(..., min_length=3, description="GCS bucket name")
    project: str = Field(..., description="GCP project ID")
    credentials_json: SecretStr = Field(..., description="GCP service account JSON")


class AzureBlobStateStorageConfig(BaseModel):
    """Azure Blob Storage state configuration."""

    provider: StateStorageProvider = StateStorageProvider.AZURE_BLOB
    storage_account_name: str = Field(..., description="Azure storage account name")
    container_name: str = Field(..., description="Blob container name")
    access_key: SecretStr = Field(..., description="Storage account access key")


class StateStorageConfigCreate(BaseModel):
    """Request to create/update state storage configuration."""

    config: S3StateStorageConfig | GCSStateStorageConfig | AzureBlobStateStorageConfig


class StateStorageConfigResponse(BaseModel):
    """Response containing state storage configuration (without secrets)."""

    provider: StateStorageProvider
    bucket: str | None = None
    container_name: str | None = None
    region: str | None = None
    endpoint_url: str | None = None
    is_valid: bool = False
    validated_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class StateStorageValidationResult(BaseModel):
    """Result of state storage validation."""

    is_valid: bool
    provider: StateStorageProvider
    error_message: str | None = None
    bucket_exists: bool = False
    can_write: bool = False
    can_read: bool = False


def serialize_state_storage_config(
    config: S3StateStorageConfig | GCSStateStorageConfig | AzureBlobStateStorageConfig,
) -> dict[str, Any]:
    """Serialize state storage config for database storage.

    Secrets are stored encrypted in the database.

    Args:
        config: State storage configuration

    Returns:
        Dict suitable for JSONB storage (secrets as plaintext for encryption layer)
    """
    from src.utils.credential_encryption import encrypt_token

    if isinstance(config, S3StateStorageConfig):
        # Encrypt secrets before storage
        encrypted_access_key = encrypt_token(config.access_key_id.get_secret_value())
        encrypted_secret_key = encrypt_token(config.secret_access_key.get_secret_value())

        return {
            "provider": config.provider.value,
            "bucket": config.bucket,
            "region": config.region,
            "endpoint_url": config.endpoint_url,
            "encrypted_access_key_id": encrypted_access_key.hex(),
            "encrypted_secret_access_key": encrypted_secret_key.hex(),
            "encrypt": config.encrypt,
            "force_path_style": config.force_path_style,
        }
    elif isinstance(config, GCSStateStorageConfig):
        encrypted_creds = encrypt_token(config.credentials_json.get_secret_value())
        return {
            "provider": config.provider.value,
            "bucket": config.bucket,
            "project": config.project,
            "encrypted_credentials_json": encrypted_creds.hex(),
        }
    elif isinstance(config, AzureBlobStateStorageConfig):
        encrypted_key = encrypt_token(config.access_key.get_secret_value())
        return {
            "provider": config.provider.value,
            "storage_account_name": config.storage_account_name,
            "container_name": config.container_name,
            "encrypted_access_key": encrypted_key.hex(),
        }
    else:
        raise ValueError(f"Unsupported config type: {type(config)}")


def deserialize_state_storage_config(
    data: dict[str, Any],
) -> S3StateStorageConfig | GCSStateStorageConfig | AzureBlobStateStorageConfig | None:
    """Deserialize state storage config from database.

    Args:
        data: JSONB data from database

    Returns:
        Deserialized configuration or None if invalid
    """
    from src.utils.credential_encryption import decrypt_token

    if not data:
        return None

    provider = data.get("provider")

    try:
        if provider in {"s3", "minio"}:
            access_key = decrypt_token(bytes.fromhex(data["encrypted_access_key_id"]))
            secret_key = decrypt_token(bytes.fromhex(data["encrypted_secret_access_key"]))

            return S3StateStorageConfig(
                provider=StateStorageProvider(provider),
                bucket=data["bucket"],
                region=data.get("region", "us-east-1"),
                endpoint_url=data.get("endpoint_url"),
                access_key_id=SecretStr(access_key),
                secret_access_key=SecretStr(secret_key),
                encrypt=data.get("encrypt", True),
                force_path_style=data.get("force_path_style", False),
            )
        elif provider == "gcs":
            creds_json = decrypt_token(bytes.fromhex(data["encrypted_credentials_json"]))
            return GCSStateStorageConfig(
                provider=StateStorageProvider.GCS,
                bucket=data["bucket"],
                project=data["project"],
                credentials_json=SecretStr(creds_json),
            )
        elif provider == "azure_blob":
            access_key = decrypt_token(bytes.fromhex(data["encrypted_access_key"]))
            return AzureBlobStateStorageConfig(
                provider=StateStorageProvider.AZURE_BLOB,
                storage_account_name=data["storage_account_name"],
                container_name=data["container_name"],
                access_key=SecretStr(access_key),
            )
    except Exception:
        return None

    return None


def config_to_response(
    data: dict[str, Any],
    validated_at: datetime | None = None,
    created_at: datetime | None = None,
    updated_at: datetime | None = None,
) -> StateStorageConfigResponse:
    """Convert database config to safe response (no secrets).

    Args:
        data: JSONB data from database
        validated_at: When config was last validated
        created_at: When config was created
        updated_at: When config was last updated

    Returns:
        Safe response without sensitive data
    """
    if not data:
        return StateStorageConfigResponse(
            provider=StateStorageProvider.S3,
            is_valid=False,
        )

    provider = StateStorageProvider(data.get("provider", "s3"))

    return StateStorageConfigResponse(
        provider=provider,
        bucket=data.get("bucket"),
        container_name=data.get("container_name"),
        region=data.get("region"),
        endpoint_url=data.get("endpoint_url"),
        is_valid=validated_at is not None,
        validated_at=validated_at,
        created_at=created_at,
        updated_at=updated_at,
    )
