"""
Provider credential management API.
T104 [US2] - Add, update, revoke credentials; verify; health check.
"""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from src.api.middleware.auth import CurrentUser
from src.models.provider import (
    ProviderCredential,
    ProviderCredentialCreate,
    ProviderCredentialList,
    ProviderCredentialUpdate,
    ProviderHealth,
    ProviderType,
    ProviderValidationResult,
)
from src.models.provider_schema import (
    CredentialFieldSchema,
    FieldValidation,
    ProviderSchemaResponse,
    SelectOption,
)
from src.services.provider_health_service import provider_health_service
from src.services.provider_service import provider_service

router = APIRouter(prefix="/providers", tags=["providers"])


class VerifyCredentialsRequest(BaseModel):
    """Request to verify provider credentials."""

    token: str
    account_id: str | None = None


# =============================================================================
# Provider Schemas (must be before /{credential_id} routes to avoid collision)
# =============================================================================


@router.get("/schema", response_model=list[ProviderSchemaResponse])
async def get_provider_schemas() -> list[ProviderSchemaResponse]:
    """Return credential field schemas for all supported providers.

    Used by the frontend to dynamically render provider configuration forms
    instead of hardcoding forms per provider (Generative UI pattern).
    """
    return [
        ProviderSchemaResponse(
            provider="digitalocean",
            display_name="DigitalOcean",
            description="Deploy to DigitalOcean App Platform, Droplets, and Kubernetes",
            icon="digitalocean",
            docs_url="https://docs.digitalocean.com/reference/api/",
            status="available",
            credential_fields=[
                CredentialFieldSchema(
                    key="do_token",
                    label="API Token",
                    type="password",
                    placeholder="dop_v1_xxxxxxxx",
                    help_url="https://cloud.digitalocean.com/account/api/tokens",
                    required=True,
                    validation=FieldValidation(
                        pattern=r"^dop_v1_[a-f0-9]{64}$",
                        error_message="Must be a valid DigitalOcean API token (starts with dop_v1_)",
                    ),
                ),
            ],
            supported_regions=[
                "nyc1",
                "nyc3",
                "sfo3",
                "ams3",
                "sgp1",
                "lon1",
                "fra1",
                "tor1",
                "blr1",
                "syd1",
            ],
            default_region="nyc1",
        ),
        ProviderSchemaResponse(
            provider="aws",
            display_name="Amazon Web Services",
            description="Deploy to EC2, ECS, Lambda, and more",
            icon="aws",
            docs_url="https://docs.aws.amazon.com/",
            status="coming_soon",
            credential_fields=[
                CredentialFieldSchema(
                    key="aws_access_key_id",
                    label="Access Key ID",
                    type="text",
                    placeholder="AKIAIOSFODNN7EXAMPLE",
                    help_url="https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_access-keys.html",
                    required=True,
                    validation=FieldValidation(
                        pattern=r"^AKIA[0-9A-Z]{16}$",
                        error_message="Must be a valid AWS Access Key ID (starts with AKIA)",
                    ),
                ),
                CredentialFieldSchema(
                    key="aws_secret_access_key",
                    label="Secret Access Key",
                    type="password",
                    placeholder="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
                    required=True,
                ),
                CredentialFieldSchema(
                    key="aws_region",
                    label="Default Region",
                    type="select",
                    required=True,
                    options=[
                        SelectOption(value="us-east-1", label="US East (N. Virginia)"),
                        SelectOption(value="us-east-2", label="US East (Ohio)"),
                        SelectOption(value="us-west-1", label="US West (N. California)"),
                        SelectOption(value="us-west-2", label="US West (Oregon)"),
                        SelectOption(value="eu-west-1", label="EU (Ireland)"),
                        SelectOption(value="eu-central-1", label="EU (Frankfurt)"),
                        SelectOption(value="ap-southeast-1", label="Asia Pacific (Singapore)"),
                        SelectOption(value="ap-northeast-1", label="Asia Pacific (Tokyo)"),
                    ],
                ),
            ],
            supported_regions=[
                "us-east-1",
                "us-east-2",
                "us-west-1",
                "us-west-2",
                "eu-west-1",
                "eu-central-1",
                "ap-southeast-1",
                "ap-northeast-1",
            ],
            default_region="us-east-1",
        ),
        ProviderSchemaResponse(
            provider="gcp",
            display_name="Google Cloud Platform",
            description="Deploy to Cloud Run, GKE, and Compute Engine",
            icon="gcp",
            docs_url="https://cloud.google.com/docs",
            status="coming_soon",
            credential_fields=[
                CredentialFieldSchema(
                    key="gcp_service_account_json",
                    label="Service Account Key (JSON)",
                    type="textarea",
                    placeholder='{"type": "service_account", "project_id": "..."}',
                    help_url="https://cloud.google.com/iam/docs/keys-create-delete",
                    required=True,
                ),
                CredentialFieldSchema(
                    key="gcp_project_id",
                    label="Project ID",
                    type="text",
                    placeholder="my-project-123456",
                    required=True,
                ),
                CredentialFieldSchema(
                    key="gcp_region",
                    label="Default Region",
                    type="select",
                    required=True,
                    options=[
                        SelectOption(value="us-central1", label="US Central (Iowa)"),
                        SelectOption(value="us-east1", label="US East (South Carolina)"),
                        SelectOption(value="europe-west1", label="Europe West (Belgium)"),
                        SelectOption(value="asia-east1", label="Asia East (Taiwan)"),
                    ],
                ),
            ],
            supported_regions=["us-central1", "us-east1", "europe-west1", "asia-east1"],
            default_region="us-central1",
        ),
        ProviderSchemaResponse(
            provider="azure",
            display_name="Microsoft Azure",
            description="Deploy to App Service, AKS, and Azure Functions",
            icon="azure",
            docs_url="https://docs.microsoft.com/en-us/azure/",
            status="coming_soon",
            credential_fields=[
                CredentialFieldSchema(
                    key="azure_subscription_id",
                    label="Subscription ID",
                    type="text",
                    placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
                    required=True,
                ),
                CredentialFieldSchema(
                    key="azure_tenant_id",
                    label="Tenant ID",
                    type="text",
                    placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
                    required=True,
                ),
                CredentialFieldSchema(
                    key="azure_client_id",
                    label="Client ID (App ID)",
                    type="text",
                    placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
                    required=True,
                ),
                CredentialFieldSchema(
                    key="azure_client_secret",
                    label="Client Secret",
                    type="password",
                    placeholder="Enter client secret",
                    required=True,
                ),
                CredentialFieldSchema(
                    key="azure_region",
                    label="Default Region",
                    type="select",
                    required=True,
                    options=[
                        SelectOption(value="eastus", label="East US"),
                        SelectOption(value="westus2", label="West US 2"),
                        SelectOption(value="westeurope", label="West Europe"),
                        SelectOption(value="southeastasia", label="Southeast Asia"),
                    ],
                ),
            ],
            supported_regions=["eastus", "westus2", "westeurope", "southeastasia"],
            default_region="eastus",
        ),
        ProviderSchemaResponse(
            provider="cloudflare",
            display_name="Cloudflare",
            description="Deploy to Cloudflare Pages, Workers, and R2",
            icon="cloudflare",
            docs_url="https://developers.cloudflare.com/",
            status="coming_soon",
            credential_fields=[
                CredentialFieldSchema(
                    key="cloudflare_api_token",
                    label="API Token",
                    type="password",
                    placeholder="Enter your Cloudflare API token",
                    help_url="https://developers.cloudflare.com/fundamentals/api/get-started/create-token/",
                    required=True,
                ),
                CredentialFieldSchema(
                    key="cloudflare_account_id",
                    label="Account ID",
                    type="text",
                    placeholder="Enter your account ID",
                    help_url="https://developers.cloudflare.com/fundamentals/setup/find-account-and-zone-ids/",
                    required=True,
                ),
            ],
            supported_regions=["auto"],
            default_region="auto",
        ),
    ]


# =============================================================================
# Provider Health (must be before /{credential_id} routes to avoid collision)
# =============================================================================


@router.get("/health", response_model=list[ProviderHealth])
async def get_all_provider_health() -> list[ProviderHealth]:
    """Get health status of all supported providers.

    Returns cached status (5 minute TTL) from provider status pages.
    """
    return await provider_health_service.check_all_providers()


@router.get("/health/{provider}", response_model=ProviderHealth)
async def get_provider_health(
    provider: ProviderType,
) -> ProviderHealth:
    """Get health status of a specific provider."""
    return await provider_health_service.check_health(provider)


@router.get("/health/{provider}/warnings", response_model=list[str])
async def get_deployment_warnings(
    provider: ProviderType,
) -> list[str]:
    """Get deployment warnings based on provider health.

    Returns an empty list if the provider is fully operational.
    """
    return await provider_health_service.get_deployment_warnings(provider)


# =============================================================================
# Credential Verification (must be before /{credential_id} routes)
# =============================================================================


@router.post("/{provider}/verify", response_model=ProviderValidationResult)
async def verify_credentials(
    user: CurrentUser,
    provider: ProviderType,
    request: VerifyCredentialsRequest,
) -> ProviderValidationResult:
    """Verify credentials for a provider by making a test API call.

    This does not store the credentials - use POST /providers to save them.
    """
    return await provider_service.validate_credentials(
        provider=provider,
        token=request.token,
        account_id=request.account_id,
    )


# =============================================================================
# Credential Management
# =============================================================================


@router.get("", response_model=ProviderCredentialList)
async def list_credentials(user: CurrentUser) -> ProviderCredentialList:
    """List all provider credentials for the authenticated user.

    Returns credentials without the actual tokens (only hints).
    """
    # Resolve user_id to database UUID
    db_user_id = await user.get_db_user_id()
    if not db_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    return await provider_service.list_credentials(str(db_user_id))


@router.post("", response_model=ProviderCredential, status_code=status.HTTP_201_CREATED)
async def add_credential(
    user: CurrentUser,
    credential: ProviderCredentialCreate,
) -> ProviderCredential:
    """Add a new provider credential.

    The token will be encrypted before storage.
    If a credential already exists for this provider, it will be updated.
    """
    # Resolve user_id to database UUID
    db_user_id = await user.get_db_user_id()
    if not db_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    return await provider_service.add_credential(
        user_id=str(db_user_id),
        credential=credential,
    )


@router.get("/{credential_id}", response_model=ProviderCredential)
async def get_credential(
    user: CurrentUser,
    credential_id: UUID,
) -> ProviderCredential:
    """Get a specific credential."""
    # Resolve user_id to database UUID
    db_user_id = await user.get_db_user_id()
    if not db_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    credential = await provider_service.get_credential(
        user_id=str(db_user_id),
        credential_id=str(credential_id),
    )

    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Credential not found",
        )

    return credential


@router.patch("/{credential_id}", response_model=ProviderCredential)
async def update_credential(
    user: CurrentUser,
    credential_id: UUID,
    update: ProviderCredentialUpdate,
) -> ProviderCredential:
    """Update a credential's token."""
    # Resolve user_id to database UUID
    db_user_id = await user.get_db_user_id()
    if not db_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    try:
        return await provider_service.update_credential(
            user_id=str(db_user_id),
            credential_id=str(credential_id),
            token=update.token,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e


@router.delete("/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_credential(
    user: CurrentUser,
    credential_id: UUID,
) -> None:
    """Revoke/delete a credential."""
    # Resolve user_id to database UUID
    db_user_id = await user.get_db_user_id()
    if not db_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    try:
        await provider_service.revoke_credential(
            user_id=str(db_user_id),
            credential_id=str(credential_id),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
