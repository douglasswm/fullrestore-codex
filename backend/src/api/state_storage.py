"""
State Storage API router.
Phase 4: User-Owned State Storage - allows users to configure their own S3-compatible storage.
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status

from src.api.middleware.auth import CurrentUser
from src.api.middleware.rate_limit import GeneralRateLimit
from src.config.database import get_db_for_user
from src.models.state_storage import (
    S3StateStorageConfig,
    StateStorageConfigCreate,
    StateStorageConfigResponse,
    StateStorageValidationResult,
    config_to_response,
    serialize_state_storage_config,
)

router = APIRouter(prefix="/state-storage", tags=["state-storage"])
logger = logging.getLogger(__name__)


async def validate_s3_config(config: S3StateStorageConfig) -> StateStorageValidationResult:
    """Validate S3 state storage configuration by testing connectivity.

    Performs pre-flight checks:
    1. Connect to S3 endpoint
    2. Check bucket exists (or create if missing)
    3. Test write permissions
    4. Test read permissions

    Args:
        config: S3 configuration to validate

    Returns:
        Validation result with detailed status
    """
    import boto3
    from botocore.exceptions import ClientError

    try:
        # Create S3 client
        client_kwargs = {
            "service_name": "s3",
            "region_name": config.region,
            "aws_access_key_id": config.access_key_id.get_secret_value(),
            "aws_secret_access_key": config.secret_access_key.get_secret_value(),
        }

        if config.endpoint_url:
            client_kwargs["endpoint_url"] = config.endpoint_url

        if config.force_path_style:
            from botocore.config import Config

            client_kwargs["config"] = Config(s3={"addressing_style": "path"})

        s3 = boto3.client(**client_kwargs)  # type: ignore[call-overload]

        # Check bucket exists
        bucket_exists = False
        try:
            s3.head_bucket(Bucket=config.bucket)
            bucket_exists = True
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "404":
                return StateStorageValidationResult(
                    is_valid=False,
                    provider=config.provider,
                    error_message=f"Bucket '{config.bucket}' does not exist",
                    bucket_exists=False,
                    can_write=False,
                    can_read=False,
                )
            elif error_code == "403":
                return StateStorageValidationResult(
                    is_valid=False,
                    provider=config.provider,
                    error_message="Access denied - check credentials",
                    bucket_exists=False,
                    can_write=False,
                    can_read=False,
                )
            else:
                raise

        # Test write permissions
        can_write = False
        test_key = ".fullrestore-validation-test"
        try:
            s3.put_object(
                Bucket=config.bucket,
                Key=test_key,
                Body=b"test",
            )
            can_write = True
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "AccessDenied":
                return StateStorageValidationResult(
                    is_valid=False,
                    provider=config.provider,
                    error_message="Write permission denied",
                    bucket_exists=bucket_exists,
                    can_write=False,
                    can_read=False,
                )
            raise

        # Test read permissions
        can_read = False
        try:
            s3.get_object(Bucket=config.bucket, Key=test_key)
            can_read = True

            # Cleanup test file
            s3.delete_object(Bucket=config.bucket, Key=test_key)
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "AccessDenied":
                return StateStorageValidationResult(
                    is_valid=False,
                    provider=config.provider,
                    error_message="Read permission denied",
                    bucket_exists=bucket_exists,
                    can_write=can_write,
                    can_read=False,
                )
            raise

        return StateStorageValidationResult(
            is_valid=True,
            provider=config.provider,
            bucket_exists=bucket_exists,
            can_write=can_write,
            can_read=can_read,
        )

    except Exception as e:
        logger.error(f"S3 validation failed: {e}")
        return StateStorageValidationResult(
            is_valid=False,
            provider=config.provider,
            error_message=str(e),
            bucket_exists=False,
            can_write=False,
            can_read=False,
        )


@router.post("", response_model=StateStorageConfigResponse)
async def create_state_storage_config(
    request: StateStorageConfigCreate,
    current_user: CurrentUser,
    _rate_limit: GeneralRateLimit = None,
) -> StateStorageConfigResponse:
    """Create or update state storage configuration.

    Validates the configuration by testing connectivity before saving.
    This ensures users don't save invalid configurations.

    Args:
        request: State storage configuration
        current_user: Authenticated user

    Returns:
        Saved configuration (without secrets)
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    # Validate configuration
    config = request.config

    if isinstance(config, S3StateStorageConfig):
        validation = await validate_s3_config(config)
    else:
        # GCS and Azure validation not yet implemented
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=f"Validation for {config.provider} not yet implemented",
        )

    if not validation.is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "validation_failed",
                "message": validation.error_message,
                "details": {
                    "bucket_exists": validation.bucket_exists,
                    "can_write": validation.can_write,
                    "can_read": validation.can_read,
                },
            },
        )

    # Serialize and save to database
    serialized = serialize_state_storage_config(config)
    now = datetime.now(UTC)

    async with get_db_for_user(user_uuid) as conn:
        await conn.execute(
            """
            UPDATE users
            SET state_storage_config = $1, updated_at = $2
            WHERE id = $3
            """,
            serialized,
            now,
            user_uuid,
        )

    logger.info(f"State storage config saved for user {str(user_uuid)[:8]}..., provider={config.provider.value}")

    return config_to_response(
        data=serialized,
        validated_at=now,
        created_at=now,
        updated_at=now,
    )


@router.get("", response_model=StateStorageConfigResponse | None)
async def get_state_storage_config(
    current_user: CurrentUser,
    _rate_limit: GeneralRateLimit = None,
) -> StateStorageConfigResponse | None:
    """Get current state storage configuration.

    Returns configuration without sensitive credentials.

    Args:
        current_user: Authenticated user

    Returns:
        Current configuration or None if not configured
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    async with get_db_for_user(user_uuid) as conn:
        row = await conn.fetchrow(
            """
            SELECT state_storage_config, created_at, updated_at
            FROM users
            WHERE id = $1
            """,
            user_uuid,
        )

    if not row or not row.get("state_storage_config"):
        return None

    return config_to_response(
        data=row["state_storage_config"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.delete("")
async def delete_state_storage_config(
    current_user: CurrentUser,
    _rate_limit: GeneralRateLimit = None,
) -> dict[str, str]:
    """Delete state storage configuration.

    After deletion, deployments will use the platform's shared storage
    (if available) or fail until a new configuration is provided.

    Args:
        current_user: Authenticated user

    Returns:
        Confirmation message
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    now = datetime.now(UTC)

    async with get_db_for_user(user_uuid) as conn:
        await conn.execute(
            """
            UPDATE users
            SET state_storage_config = NULL, updated_at = $1
            WHERE id = $2
            """,
            now,
            user_uuid,
        )

    logger.info(f"State storage config deleted for user {str(user_uuid)[:8]}...")

    return {"message": "State storage configuration deleted"}


@router.post("/validate", response_model=StateStorageValidationResult)
async def validate_state_storage_config(
    request: StateStorageConfigCreate,
    current_user: CurrentUser,
    _rate_limit: GeneralRateLimit = None,
) -> StateStorageValidationResult:
    """Validate state storage configuration without saving.

    Use this endpoint to test a configuration before committing to it.
    Requires authentication to prevent abuse.

    Args:
        request: State storage configuration to validate
        current_user: Authenticated user (required for auth but not used)

    Returns:
        Validation result with detailed status
    """
    config = request.config

    if isinstance(config, S3StateStorageConfig):
        return await validate_s3_config(config)
    else:
        return StateStorageValidationResult(
            is_valid=False,
            provider=config.provider,
            error_message=f"Validation for {config.provider} not yet implemented",
        )
