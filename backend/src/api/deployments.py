"""
Deployments API router.
T070 [US1] - Deployment CRUD and management endpoints.
"""

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, status
from pydantic import BaseModel, Field

import celery_config  # noqa: F401 - Import celery app to ensure tasks are registered
from src.api.middleware.auth import AuthenticatedUser, decode_token, get_current_user
from src.api.middleware.rate_limit import AnalysisRateLimit, DeploymentRateLimit
from src.exceptions import QuotaExceededError
from src.models.cloud_provider import CloudProvider, get_default_region
from src.models.deployment import (
    BatchDeploymentRequest,
    BatchDeploymentResponse,
    DeploymentStatus,
    PullRequestStatus,
)
from src.models.deployment_intent import (
    DeploymentIntent,
    DeploymentMode,
    ResourceSpec,
    ScalingConfig,
    ScalingTier,
)
from src.models.deployment_log import LogType
from src.models.project_type import ProjectType
from src.services.analysis_service import analysis_service
from src.services.baml_cognitive_service import get_cognitive_service
from src.services.cognitive_service import cognitive_service
from src.services.deployment_service import deployment_service
from src.services.execution_service import execution_service
from src.services.github_service import github_service
from src.services.log_service import log_service, websocket_manager
from src.services.provider_service import provider_service
from src.services.quota_service import quota_service
from src.services.sbom_service import get_sbom_service
from src.utils.credential_encryption import encrypt_credentials
from src.utils.error_sanitizer import sanitize_error
from src.utils.provider_utils import cloud_provider_to_provider_type
from src.workers.deployment_worker import deploy_task, rollback_task

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/deployments", tags=["deployments"])


async def resolve_provider_credentials(
    provider: CloudProvider,
    provided_credentials: dict[str, str] | None,
    user_uuid: UUID,
    check_validity: bool = True,
) -> dict[str, str]:
    """Resolve provider credentials from request or storage.

    Args:
        provider: Target cloud provider
        provided_credentials: Credentials from request (if any)
        user_uuid: User's database UUID
        check_validity: Whether to check if stored credentials are marked valid

    Returns:
        Resolved credentials dict

    Raises:
        HTTPException: If credentials cannot be resolved
    """
    if provided_credentials:
        return provided_credentials

    # Convert CloudProvider to ProviderType for credential lookup
    provider_type = cloud_provider_to_provider_type(provider)
    if provider_type is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Provider '{provider.value}' does not support stored credentials yet. "
            f"Please provide credentials in the request.",
        )

    # Fetch stored credentials
    stored_creds = await provider_service.get_decrypted_credentials(
        user_id=str(user_uuid),
        provider=provider_type,
    )
    if not stored_creds:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No stored credentials for provider '{provider.value}'. "
            f"Please add credentials in Settings > Providers.",
        )

    # Check if credentials are marked as valid
    if check_validity:
        credential_record = await provider_service.get_credential_by_provider(
            user_id=user_uuid,
            provider=provider_type,
        )
        if credential_record and not credential_record.is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Stored credentials for '{provider.value}' are invalid or expired. "
                f"Please update your credentials in Settings > Providers.",
            )

    return stored_creds


class DeploymentRequest(BaseModel):
    """Request to create a new deployment.

    All deployments use GitOps workflow (PR-based approval).
    Credentials are optional - if not provided, stored credentials will be used.
    """

    repository_url: str
    branch: str = "main"
    provider: CloudProvider = CloudProvider.DIGITALOCEAN
    provider_credentials: dict[str, str] | None = None  # Optional - uses stored if not provided
    env_values: dict[str, str] | None = None
    scaling_tier: ScalingTier = ScalingTier.STARTER
    user_preferences: str | None = Field(
        default=None,
        max_length=500,
        description="Natural language infrastructure preferences",
    )
    target_repo: str | None = Field(
        default=None,
        description="Target repository for Terraform files (defaults to source repo)",
    )


class ServiceDeploymentConfig(BaseModel):
    """Configuration for a single service in multi-service deployment."""

    name: str
    source_dir: str
    project_type: ProjectType
    deployment_mode: DeploymentMode = DeploymentMode.BUILDPACK
    dockerfile_path: str | None = None
    exposed_port: int | None = None
    build_command: str | None = None
    start_command: str | None = None
    env_values: dict[str, str] = {}
    scaling_tier: ScalingTier = ScalingTier.STARTER


class MultiServiceDeploymentRequest(BaseModel):
    """Request to deploy multiple services from a single repository."""

    repository_url: str
    branch: str = "main"
    provider: CloudProvider = CloudProvider.DIGITALOCEAN
    provider_credentials: dict[str, str] | None = None  # Optional - uses stored if not provided
    services: list[ServiceDeploymentConfig]
    shared_env_values: dict[str, str] = {}
    user_preferences: str | None = Field(
        default=None,
        max_length=500,
        description="Natural language infrastructure preferences",
    )


class MultiServiceDeploymentResponse(BaseModel):
    """Response for multi-service deployment."""

    task_ids: list[str]
    services: list[str]
    status: str
    message: str


class DeploymentPreviewRequest(BaseModel):
    """Request to preview deployment configuration."""

    repository_url: str
    branch: str = "main"
    provider: CloudProvider = CloudProvider.DIGITALOCEAN
    scaling_tier: ScalingTier = ScalingTier.STARTER
    user_preferences: str | None = Field(
        default=None,
        max_length=500,
        description="Natural language infrastructure preferences",
    )


class DeploymentResponse(BaseModel):
    """Response for deployment operations."""

    id: str
    repository_url: str
    status: DeploymentStatus
    provider: str
    region: str | None = None
    live_url: str | None = None
    error_message: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Security scan fields
    security_scan_status: str | None = None  # passed, warning, error, unavailable
    security_issues_count: int | None = None


class DeploymentPreviewResponse(BaseModel):
    """Response for deployment preview."""

    intent: dict[str, Any]
    estimated_cost: dict[str, Any]  # Contains monthly, hourly (float) and currency (str)
    ascii_diagram: str | None = None
    terraform_preview: dict[str, str] | None = None  # {main_tf, variables_tf, outputs_tf}
    warnings: list[str] = []


class InfrastructureResource(BaseModel):
    """Infrastructure resource from refinement."""

    id: str
    name: str
    type: str  # database, load_balancer, redis, spaces_bucket, etc.
    spec: dict[str, Any]
    monthly_cost_usd: float | None = None


class ConversationMessage(BaseModel):
    """Message in refinement conversation history."""

    role: str  # "user" or "assistant"
    content: str


class RefineIntentRequest(BaseModel):
    """Request to refine deployment configuration."""

    current_intent: dict[str, Any]
    current_resources: list[InfrastructureResource] = []
    message: str = Field(..., max_length=500)
    conversation_history: list[ConversationMessage] | None = None
    repository_url: str
    branch: str = "main"


class IntentChangeResponse(BaseModel):
    """A single change to the deployment intent."""

    field: str
    old_value: Any
    new_value: Any
    reason: str


class ResourceChangeResponse(BaseModel):
    """A single change to infrastructure resources."""

    action: str  # add, modify, remove
    resource_type: str
    resource_name: str
    reason: str


class RefineIntentResponse(BaseModel):
    """Response for deployment refinement."""

    updated_intent: dict[str, Any]
    updated_resources: list[InfrastructureResource]
    intent_changes: list[IntentChangeResponse]
    resource_changes: list[ResourceChangeResponse]
    message: str
    estimated_cost: dict[str, Any]  # Contains monthly, hourly (float), currency (str), source, breakdown
    validation_errors: list[str] = []
    terraform_preview: dict[str, str] | None = None  # {main_tf, variables_tf, outputs_tf}
    ascii_diagram: str | None = None  # Architecture diagram


class DeploymentLogResponse(BaseModel):
    """Response for deployment logs."""

    logs: list[dict[str, Any]]
    total: int
    has_more: bool


class TaskResponse(BaseModel):
    """Response for async task creation."""

    task_id: str
    status: str
    message: str


@router.post("", response_model=TaskResponse)
async def create_deployment(
    request: DeploymentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    _rate_limit: DeploymentRateLimit = None,
) -> TaskResponse:
    """Create a new deployment.

    Starts an async deployment task and returns the task ID.
    Use WebSocket or polling to track progress.
    """
    from src.services.repository_service import repository_service

    user_id = current_user.user_id

    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication not found. Please re-authenticate.",
        )

    # Resolve user_id to database UUID (needed for deployment record creation)
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Check quota
    try:
        await quota_service.check_deployment_quota(user_id)
        await quota_service.check_concurrent_quota(user_id)
    except QuotaExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        ) from None

    # Get GitHub App installation token for repository access
    installation = await github_service.get_installation_for_user(current_user.github_username)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed. Please install the GitHub App to deploy.",
        )

    installation_id = installation["id"]
    access_token = await github_service.get_installation_access_token(installation_id)

    # Resolve repository from database (must be connected first)
    repo = await repository_service.get_by_github_full_name(user_uuid, request.repository_url)
    if not repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository {request.repository_url} not found. Please connect it first.",
        )

    # Resolve credentials - use provided or fetch from storage
    credentials = await resolve_provider_credentials(
        provider=request.provider,
        provided_credentials=request.provider_credentials,
        user_uuid=user_uuid,
        check_validity=True,
    )

    # Create deployment record FIRST (before queuing Celery task)
    # This ensures the record exists when the worker tries to update it
    deployment = await deployment_service.create_deployment(
        user_id=user_uuid,
        repository_id=repo.id,
        provider=request.provider.value,
        deployment_intent={},  # Will be populated by worker after analysis
    )

    # Encrypt credentials before passing to Celery
    encrypted_credentials = encrypt_credentials(credentials)

    # Start async deployment task via Celery, passing the deployment_id
    try:
        deploy_task.delay(
            deployment_id=str(deployment.id),
            user_id=user_id,
            repository_url=request.repository_url,
            access_token=access_token,
            provider=request.provider.value,
            provider_credentials=encrypted_credentials,
            branch=request.branch,
            env_values=request.env_values,
            user_preferences=request.user_preferences,
            target_repo=request.target_repo,
        )
    except Exception as e:
        # Mark deployment as failed if Celery queue fails
        await deployment_service.update_deployment_status(
            deployment.id,
            DeploymentStatus.FAILED,
            error_message=f"Failed to queue deployment: {e}",
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Deployment service temporarily unavailable. Please try again.",
        ) from e

    return TaskResponse(
        task_id=str(deployment.id),  # Return deployment_id, not Celery task.id
        status="pending",
        message="Deployment queued. Infrastructure provisioning will begin shortly.",
    )


@router.post("/batch", response_model=BatchDeploymentResponse)
async def create_batch_deployment(
    request: BatchDeploymentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> BatchDeploymentResponse:
    """Create multiple deployments in parallel.

    Deploys up to 10 repositories concurrently to their specified providers.
    Returns list of successful deployment IDs and any failures.
    """
    user_id = current_user.user_id

    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication not found. Please re-authenticate.",
        )

    # Check batch quota
    try:
        for _ in request.deployments:
            await quota_service.check_deployment_quota(user_id)
        await quota_service.check_concurrent_quota(user_id)
    except QuotaExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        ) from None

    # Get GitHub App installation token
    installation = await github_service.get_installation_for_user(current_user.github_username)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed. Please install the GitHub App to deploy.",
        )

    installation_id = installation["id"]
    access_token = await github_service.get_installation_access_token(installation_id)

    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Collect provider credentials from stored credentials
    provider_credentials: dict[str, dict[str, str]] = {}
    for deployment in request.deployments:
        provider_str = deployment.provider
        if provider_str not in provider_credentials:
            # Convert provider string to ProviderType for credential lookup
            provider_type = cloud_provider_to_provider_type(CloudProvider(provider_str))
            if provider_type is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Provider '{provider_str}' does not support stored credentials yet.",
                )

            # Fetch stored credentials
            credentials = await provider_service.get_decrypted_credentials(
                user_id=str(user_uuid),
                provider=provider_type,
            )
            if not credentials:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"No stored credentials for provider '{provider_str}'. "
                    f"Please add credentials in Settings > Providers.",
                )
            provider_credentials[provider_str] = credentials

    try:
        result = await execution_service.batch_deploy(
            user_id=user_id,
            deployments=request.deployments,
            provider_credentials=provider_credentials,
            access_token=access_token,
        )

        return BatchDeploymentResponse(
            deployment_ids=result.deployment_ids,
            failed=result.failed,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e


@router.post("/multi", response_model=MultiServiceDeploymentResponse)
async def create_multi_service_deployment(
    request: MultiServiceDeploymentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> MultiServiceDeploymentResponse:
    """Deploy multiple services from a single repository.

    This endpoint handles monorepo deployments where multiple services
    (frontend, backend, workers, etc.) need to be deployed as separate
    DigitalOcean Apps.

    Each service is deployed independently with its own:
    - Source directory
    - Build configuration
    - Environment variables
    - Scaling settings
    """
    from src.services.repository_service import repository_service

    user_id = current_user.user_id

    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication not found. Please re-authenticate.",
        )

    # Resolve user_id to database UUID (needed for deployment record creation)
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Check quota for all services
    try:
        # Check if user can deploy this many services
        for _ in request.services:
            await quota_service.check_deployment_quota(user_id)
        await quota_service.check_concurrent_quota(user_id)
    except QuotaExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e),
        ) from None

    # Get GitHub App installation token
    installation = await github_service.get_installation_for_user(current_user.github_username)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed. Please install the GitHub App to deploy.",
        )

    installation_id = installation["id"]
    access_token = await github_service.get_installation_access_token(installation_id)

    # Resolve repository from database (must be connected first)
    repo = await repository_service.get_by_github_full_name(user_uuid, request.repository_url)
    if not repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository {request.repository_url} not found. Please connect it first.",
        )

    # Resolve credentials - use provided or fetch from storage
    credentials = await resolve_provider_credentials(
        provider=request.provider,
        provided_credentials=request.provider_credentials,
        user_uuid=user_uuid,
        check_validity=False,  # Skip validity check for multi-service (done once at start)
    )

    # Encrypt credentials once for all services
    encrypted_credentials = encrypt_credentials(credentials)

    # Start deployment tasks for each service
    deployment_ids: list[str] = []
    service_names = []

    for service_config in request.services:
        # Merge shared env values with service-specific ones
        merged_env_values = {**request.shared_env_values, **service_config.env_values}

        # Create deployment record FIRST (before queuing Celery task)
        deployment = await deployment_service.create_deployment(
            user_id=user_uuid,
            repository_id=repo.id,
            provider=request.provider.value,
            deployment_intent={},  # Will be populated by worker after analysis
        )

        # Start async deployment task via Celery, passing the deployment_id
        try:
            deploy_task.delay(
                deployment_id=str(deployment.id),
                user_id=user_id,
                repository_url=request.repository_url,
                access_token=access_token,
                provider=request.provider.value,
                provider_credentials=encrypted_credentials,
                branch=request.branch,
                env_values=merged_env_values,
                user_preferences=request.user_preferences,
                # Multi-service specific params
                source_dir=service_config.source_dir,
                service_name=service_config.name,
                deployment_mode=service_config.deployment_mode.value,
                dockerfile_path=service_config.dockerfile_path,
                exposed_port=service_config.exposed_port,
                build_command=service_config.build_command,
                start_command=service_config.start_command,
            )
        except Exception as e:
            # Mark ALL created deployments (including current) as failed
            all_deployment_ids = [*deployment_ids, str(deployment.id)]
            for dep_id in all_deployment_ids:
                await deployment_service.update_deployment_status(
                    UUID(dep_id),
                    DeploymentStatus.FAILED,
                    error_message=f"Failed to queue deployment: {e}",
                )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Deployment service temporarily unavailable. Please try again.",
            ) from e

        deployment_ids.append(str(deployment.id))
        service_names.append(service_config.name)

    return MultiServiceDeploymentResponse(
        task_ids=deployment_ids,  # Return deployment_ids, not Celery task.ids
        services=service_names,
        status="pending",
        message=f"Queued {len(deployment_ids)} service(s) for deployment.",
    )


@router.post("/preview", response_model=DeploymentPreviewResponse)
async def preview_deployment(
    request: DeploymentPreviewRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    _rate_limit: AnalysisRateLimit = None,
) -> DeploymentPreviewResponse:
    """Preview deployment configuration without deploying.

    Analyzes the repository and generates the deployment intent
    with cost estimates and architecture diagram.
    """
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication not found. Please re-authenticate.",
        )

    # Get GitHub App installation token
    installation = await github_service.get_installation_for_user(current_user.github_username)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed. Please install the GitHub App.",
        )

    installation_id = installation["id"]

    try:
        access_token = await github_service.get_installation_access_token(installation_id)
    except Exception as e:
        logger.error(f"Failed to get GitHub access token: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=sanitize_error(e, "github_token"),
        ) from e

    # Analyze repository
    try:
        analysis = await analysis_service.analyze_repository(
            repo_full_name=request.repository_url,
            branch=request.branch,
            access_token=access_token,
        )
    except ValueError as e:
        # Validation errors with clear messages from analysis service
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except httpx.HTTPStatusError as e:
        logger.error(f"GitHub API error during analysis: {e}")
        if e.response.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Repository '{request.repository_url}' or branch '{request.branch}' not found.",
            ) from e
        elif e.response.status_code == 403:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Ensure the GitHub App is installed on this repository.",
            ) from e
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="GitHub API error. Please try again.",
        ) from e
    except Exception as e:
        logger.error(f"Failed to analyze repository: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=sanitize_error(e, "analysis"),
        ) from e

    # Build user preferences dict if text provided
    preferences_dict = None
    if request.user_preferences:
        sanitized_input = request.user_preferences.strip()[:500]
        preferences_dict = {
            "natural_language_input": sanitized_input,
            "source": "deployment_wizard",
        }

    # Generate intent using cognitive service (BAML by default, or Claude API)
    # If it fails, fall back to a simple intent based on analysis
    try:
        cog_service = get_cognitive_service()
        intent = await cog_service.generate_intent(
            analysis=analysis,
            user_preferences=preferences_dict,
            target_provider=request.provider,
            target_tier=request.scaling_tier,
        )
    except Exception as e:
        logger.warning(f"Cognitive service failed, using fallback: {e}")
        intent = _create_fallback_intent(analysis, request.provider, request.scaling_tier)

    # Estimate cost using proper pricing service
    from src.models.provider import ProviderType
    from src.services.pricing_service import DOPricingService

    try:
        # Get user's DO token for live pricing if available
        user_uuid = await current_user.get_db_user_id()
        do_token = None
        if user_uuid:
            do_credentials = await provider_service.get_decrypted_credentials(
                user_id=str(user_uuid),
                provider=ProviderType.DIGITALOCEAN,
            )
            if do_credentials:
                do_token = do_credentials.get("do_token")

        # Use canonical mapping from do_pricing.py (single source of truth)
        from src.services.pricing.do_pricing import TIER_TO_INSTANCE_SIZE

        instance_size = TIER_TO_INSTANCE_SIZE.get(intent.scaling_tier, "basic-xs")

        # Get pricing from service (use user's token for live pricing if available)
        pricing_service = DOPricingService(api_token=do_token)
        price_result = await pricing_service.get_app_platform_price(instance_size)

        # Calculate based on instance count
        instance_count: float = 1.0
        if intent.scaling:
            if intent.scaling.auto_scale:
                instance_count = (intent.scaling.min_instances + intent.scaling.max_instances) / 2
            else:
                instance_count = float(intent.scaling.min_instances)

        monthly = price_result.price * instance_count
        # Add disclaimer based on pricing source
        disclaimer = (
            "Prices from DigitalOcean API. Actual costs may vary based on usage."
            if price_result.source in ("live_api", "cached_api")
            else "Estimated prices. Connect your DigitalOcean account for live pricing."
        )
        cost = {
            "monthly": round(monthly, 2),
            "hourly": round(monthly / 730, 4),
            "currency": "USD",
            "source": price_result.source,
            "disclaimer": disclaimer,
            "instance_size": instance_size,
            "instance_count": instance_count,
        }
    except Exception as e:
        logger.warning(f"Pricing service failed, using fallback: {e}")
        # Fallback cost estimate
        cost = {
            "monthly": 5.0,
            "hourly": 0.007,
            "currency": "USD",
            "source": "fallback",
            "disclaimer": "Estimated prices (pricing service unavailable). Actual costs may vary.",
        }

    # Generate ASCII diagram using the proper renderer (deployment_target aware)
    from src.diagrams.ascii_renderer import ascii_renderer

    diagram = intent.ascii_diagram or ascii_renderer.render(intent)

    # Terraform preview generation has been migrated to Context Lake + Terraform Agent.
    # Preview is now generated on-demand during the GitOps flow.
    # For this preview endpoint, terraform_preview is not generated.
    terraform_preview = None

    # Collect warnings
    warnings = []
    if analysis.project_type == ProjectType.UNKNOWN:
        warnings.append("Project type could not be detected. Manual configuration may be needed.")
    if len(analysis.detected_env_vars) > 10:
        warnings.append(
            f"Many environment variables detected ({len(analysis.detected_env_vars)}). Ensure all are configured."
        )

    return DeploymentPreviewResponse(
        intent=intent.model_dump(),
        estimated_cost=cost,
        ascii_diagram=diagram,
        terraform_preview=terraform_preview,
        warnings=warnings,
    )


class PreviewStreamingMessage(BaseModel):
    """Message format for preview streaming WebSocket."""

    repository_url: str
    branch: str = "main"
    provider: CloudProvider = CloudProvider.DIGITALOCEAN
    scaling_tier: ScalingTier = ScalingTier.STARTER
    user_preferences: str | None = Field(
        default=None,
        max_length=500,
        description="Natural language infrastructure preferences",
    )


@router.websocket("/preview/ws")
async def preview_websocket(
    websocket: WebSocket,
) -> None:
    """WebSocket endpoint for streaming preview generation with agent status updates.

    SECURITY: Authentication is performed via the first message after connection.
    Send auth message: {"type": "auth", "token": "<jwt_token>"}

    After authentication, send preview requests:
    {
        "type": "preview",
        "data": {
            "repository_url": "owner/repo",
            "branch": "main",
            "provider": "digitalocean",
            "scaling_tier": "starter",
            "user_preferences": null
        }
    }

    The server streams responses:
    - {"type": "auth_success"}
    - {"type": "agent_status", "status": "thinking", "phase": "planning", "message": "Analyzing..."}
    - {"type": "tool_execution", "tool": {"id": "...", "tool_name": "...", "status": "running", ...}}
    - {"type": "deployment_phase", "phase": "validating"}
    - {"type": "complete", "preview": {...}}
    - {"type": "error", "error": "..."}
    """
    from src.api.middleware.auth import resolve_user_uuid

    # Accept connection first, then authenticate via message
    await websocket.accept()

    # Wait for auth message (with 10 second timeout)
    try:
        auth_data = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=10.0,
        )
        if auth_data.get("type") != "auth" or not auth_data.get("token"):
            await websocket.close(code=4001, reason="Auth message required")
            return
        auth_token = auth_data["token"]
    except TimeoutError:
        await websocket.close(code=4001, reason="Auth timeout")
        return
    except Exception:
        await websocket.close(code=4001, reason="Invalid auth")
        return

    # Validate token
    try:
        payload = decode_token(auth_token)
    except Exception:
        await websocket.close(code=4001, reason="Invalid token")
        return

    # Resolve user
    user_uuid = await resolve_user_uuid(payload.sub)
    if not user_uuid:
        await websocket.close(code=4001, reason="User not found")
        return

    # Get GitHub username from payload
    github_username = payload.github_username
    if not github_username:
        await websocket.close(code=4001, reason="GitHub authentication required")
        return

    # Send auth success
    await websocket.send_json({"type": "auth_success"})

    try:
        while True:
            # Wait for preview request
            try:
                data = await asyncio.wait_for(
                    websocket.receive_json(),
                    timeout=120.0,  # 2 minute timeout for idle
                )
            except TimeoutError:
                # Send heartbeat on timeout
                await websocket.send_json({"type": "heartbeat"})
                continue

            # Handle ping
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            # Handle preview request
            if data.get("type") != "preview":
                await websocket.send_json(
                    {
                        "type": "error",
                        "error": "Invalid message type. Expected 'preview'.",
                    }
                )
                continue

            # Validate request
            try:
                preview_data = data.get("data", {})
                request = PreviewStreamingMessage(
                    repository_url=preview_data.get("repository_url", ""),
                    branch=preview_data.get("branch", "main"),
                    provider=CloudProvider(preview_data.get("provider", "digitalocean")),
                    scaling_tier=ScalingTier(preview_data.get("scaling_tier", "starter")),
                    user_preferences=preview_data.get("user_preferences"),
                )
            except Exception as e:
                await websocket.send_json(
                    {
                        "type": "error",
                        "error": f"Invalid request format: {e}",
                    }
                )
                continue

            # Stream preview generation
            await _stream_preview_generation(
                websocket=websocket,
                request=request,
                github_username=github_username,
                user_uuid=user_uuid,
            )

    except Exception:
        pass  # Connection closed


async def _stream_preview_generation(
    websocket: WebSocket,
    request: PreviewStreamingMessage,
    github_username: str,
    user_uuid: UUID,
) -> None:
    """Stream preview generation with agent status updates.

    Args:
        websocket: WebSocket connection
        request: Preview request data
        github_username: GitHub username for API access
        user_uuid: User's database UUID
    """
    import time

    from src.diagrams.ascii_renderer import ascii_renderer
    from src.models.provider import ProviderType
    from src.services.pricing.do_pricing import TIER_TO_INSTANCE_SIZE
    from src.services.pricing_service import DOPricingService

    # Phase 1: Planning
    await websocket.send_json(
        {
            "type": "agent_status",
            "status": "thinking",
            "phase": "planning",
            "message": "Analyzing repository structure...",
        }
    )
    await websocket.send_json(
        {
            "type": "deployment_phase",
            "phase": "planning",
        }
    )

    # Get GitHub App installation token
    try:
        installation = await github_service.get_installation_for_user(github_username)
        if not installation:
            await websocket.send_json(
                {
                    "type": "error",
                    "error": "GitHub App not installed. Please install the GitHub App.",
                }
            )
            return

        installation_id = installation["id"]
        access_token = await github_service.get_installation_access_token(installation_id)
    except Exception as e:
        logger.error(f"Failed to get GitHub access token: {e}")
        await websocket.send_json(
            {
                "type": "error",
                "error": "Failed to authenticate with GitHub. Please try again.",
            }
        )
        return

    # Send tool execution for repository analysis
    tool_id_analyze = f"tool-{int(time.time() * 1000)}-analyze"
    await websocket.send_json(
        {
            "type": "tool_execution",
            "tool": {
                "id": tool_id_analyze,
                "tool_name": "analyze_repository",
                "inputs": {"repository_url": request.repository_url, "branch": request.branch},
                "status": "running",
                "started_at": datetime.now(UTC).isoformat(),
            },
        }
    )

    # Analyze repository
    try:
        analysis = await analysis_service.analyze_repository(
            repo_full_name=request.repository_url,
            branch=request.branch,
            access_token=access_token,
        )
        await websocket.send_json(
            {
                "type": "tool_execution",
                "tool": {
                    "id": tool_id_analyze,
                    "tool_name": "analyze_repository",
                    "inputs": {"repository_url": request.repository_url, "branch": request.branch},
                    "status": "success",
                    "started_at": datetime.now(UTC).isoformat(),
                    "completed_at": datetime.now(UTC).isoformat(),
                    "output": f"Detected {analysis.project_type.value} project",
                },
            }
        )
    except Exception as e:
        await websocket.send_json(
            {
                "type": "tool_execution",
                "tool": {
                    "id": tool_id_analyze,
                    "tool_name": "analyze_repository",
                    "inputs": {"repository_url": request.repository_url, "branch": request.branch},
                    "status": "error",
                    "started_at": datetime.now(UTC).isoformat(),
                    "completed_at": datetime.now(UTC).isoformat(),
                    "error_message": str(e),
                },
            }
        )
        await websocket.send_json(
            {
                "type": "error",
                "error": f"Failed to analyze repository: {e}",
            }
        )
        return

    await websocket.send_json(
        {
            "type": "agent_status",
            "status": "thinking",
            "phase": "planning",
            "message": "Generating deployment intent...",
        }
    )

    # Build user preferences dict
    preferences_dict = None
    if request.user_preferences:
        sanitized_input = request.user_preferences.strip()[:500]
        preferences_dict = {
            "natural_language_input": sanitized_input,
            "source": "deployment_wizard",
        }

    # Send tool execution for intent generation
    tool_id_intent = f"tool-{int(time.time() * 1000)}-intent"
    await websocket.send_json(
        {
            "type": "tool_execution",
            "tool": {
                "id": tool_id_intent,
                "tool_name": "generate_intent_structure",
                "inputs": {"project_type": analysis.project_type.value, "provider": request.provider.value},
                "status": "running",
                "started_at": datetime.now(UTC).isoformat(),
            },
        }
    )

    # Generate intent using cognitive service
    try:
        cog_service = get_cognitive_service()
        intent = await cog_service.generate_intent(
            analysis=analysis,
            user_preferences=preferences_dict,
            target_provider=request.provider,
            target_tier=request.scaling_tier,
        )
        await websocket.send_json(
            {
                "type": "tool_execution",
                "tool": {
                    "id": tool_id_intent,
                    "tool_name": "generate_intent_structure",
                    "inputs": {"project_type": analysis.project_type.value, "provider": request.provider.value},
                    "status": "success",
                    "started_at": datetime.now(UTC).isoformat(),
                    "completed_at": datetime.now(UTC).isoformat(),
                    "output": f"Generated {request.provider.value} deployment for {intent.scaling_tier.value} tier",
                },
            }
        )
    except Exception as e:
        logger.warning(f"Cognitive service failed, using fallback: {e}")
        await websocket.send_json(
            {
                "type": "tool_execution",
                "tool": {
                    "id": tool_id_intent,
                    "tool_name": "generate_intent_structure",
                    "inputs": {"project_type": analysis.project_type.value, "provider": request.provider.value},
                    "status": "error",
                    "started_at": datetime.now(UTC).isoformat(),
                    "completed_at": datetime.now(UTC).isoformat(),
                    "error_message": f"Fallback used: {e}",
                },
            }
        )
        intent = _create_fallback_intent(analysis, request.provider, request.scaling_tier)

    # Phase 2: Validating
    await websocket.send_json(
        {
            "type": "deployment_phase",
            "phase": "validating",
        }
    )
    await websocket.send_json(
        {
            "type": "agent_status",
            "status": "thinking",
            "phase": "validating",
            "message": "Validating deployment configuration...",
        }
    )

    # Send tool execution for pricing
    tool_id_pricing = f"tool-{int(time.time() * 1000)}-pricing"
    await websocket.send_json(
        {
            "type": "tool_execution",
            "tool": {
                "id": tool_id_pricing,
                "tool_name": "get_resource_pricing",
                "inputs": {"provider": request.provider.value, "tier": request.scaling_tier.value},
                "status": "running",
                "started_at": datetime.now(UTC).isoformat(),
            },
        }
    )

    # Estimate cost
    try:
        do_token = None
        do_credentials = await provider_service.get_decrypted_credentials(
            user_id=str(user_uuid),
            provider=ProviderType.DIGITALOCEAN,
        )
        if do_credentials:
            do_token = do_credentials.get("do_token")

        instance_size = TIER_TO_INSTANCE_SIZE.get(intent.scaling_tier, "basic-xs")
        pricing_service = DOPricingService(api_token=do_token)
        price_result = await pricing_service.get_app_platform_price(instance_size)

        instance_count: float = 1.0
        if intent.scaling:
            if intent.scaling.auto_scale:
                instance_count = (intent.scaling.min_instances + intent.scaling.max_instances) / 2
            else:
                instance_count = float(intent.scaling.min_instances)

        monthly = price_result.price * instance_count
        disclaimer = (
            "Prices from DigitalOcean API. Actual costs may vary based on usage."
            if price_result.source in ("live_api", "cached_api")
            else "Estimated prices. Connect your DigitalOcean account for live pricing."
        )
        cost = {
            "monthly": round(monthly, 2),
            "hourly": round(monthly / 730, 4),
            "currency": "USD",
            "source": price_result.source,
            "disclaimer": disclaimer,
            "instance_size": instance_size,
            "instance_count": instance_count,
        }
        await websocket.send_json(
            {
                "type": "tool_execution",
                "tool": {
                    "id": tool_id_pricing,
                    "tool_name": "get_resource_pricing",
                    "inputs": {"provider": request.provider.value, "tier": request.scaling_tier.value},
                    "status": "success",
                    "started_at": datetime.now(UTC).isoformat(),
                    "completed_at": datetime.now(UTC).isoformat(),
                    "output": f"${monthly:.2f}/month",
                },
            }
        )
    except Exception as e:
        logger.warning(f"Pricing service failed, using fallback: {e}")
        await websocket.send_json(
            {
                "type": "tool_execution",
                "tool": {
                    "id": tool_id_pricing,
                    "tool_name": "get_resource_pricing",
                    "inputs": {"provider": request.provider.value, "tier": request.scaling_tier.value},
                    "status": "error",
                    "started_at": datetime.now(UTC).isoformat(),
                    "completed_at": datetime.now(UTC).isoformat(),
                    "error_message": f"Using fallback: {e}",
                },
            }
        )
        cost = {
            "monthly": 5.0,
            "hourly": 0.007,
            "currency": "USD",
            "source": "fallback",
            "disclaimer": "Estimated prices (pricing service unavailable). Actual costs may vary.",
        }

    await websocket.send_json(
        {
            "type": "agent_status",
            "status": "thinking",
            "phase": "validating",
            "message": "Generating infrastructure preview...",
        }
    )

    # Generate ASCII diagram
    diagram = intent.ascii_diagram or ascii_renderer.render(intent)

    # Terraform preview generation migrated to Context Lake + Terraform Agent.
    # Preview is generated on-demand during GitOps flow.
    terraform_preview = None

    # Collect warnings
    warnings = []
    if analysis.project_type == ProjectType.UNKNOWN:
        warnings.append("Project type could not be detected. Manual configuration may be needed.")
    if len(analysis.detected_env_vars) > 10:
        warnings.append(
            f"Many environment variables detected ({len(analysis.detected_env_vars)}). Ensure all are configured."
        )

    # Phase 3: Complete
    await websocket.send_json(
        {
            "type": "deployment_phase",
            "phase": "completed",
        }
    )
    await websocket.send_json(
        {
            "type": "agent_status",
            "status": "complete",
            "phase": "completed",
            "message": "Preview generation complete",
        }
    )

    # Send complete preview
    await websocket.send_json(
        {
            "type": "complete",
            "preview": {
                "intent": intent.model_dump(),
                "estimated_cost": cost,
                "ascii_diagram": diagram,
                "terraform_preview": terraform_preview,
                "warnings": warnings,
            },
        }
    )


@router.post("/refine", response_model=RefineIntentResponse)
async def refine_deployment(
    request: RefineIntentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    _rate_limit: AnalysisRateLimit = None,
) -> RefineIntentResponse:
    """Refine deployment configuration using AI.

    Takes the current deployment intent and infrastructure resources,
    along with a natural language message, and returns updated configuration
    based on user's request.

    Rate limited to 50 requests/hour per user.
    """
    from src.models.provider import ProviderType
    from src.services.pricing.do_pricing import calculate_proposal_total_cost_live

    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication not found. Please re-authenticate.",
        )

    # Validate message length (already enforced by Pydantic, but double-check)
    if len(request.message.strip()) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Refinement message cannot be empty.",
        )

    # Resolve user_id to database UUID for credential lookup
    user_uuid = await current_user.get_db_user_id()

    # Build conversation context
    conversation_context = []
    if request.conversation_history:
        conversation_context = [{"role": msg.role, "content": msg.content} for msg in request.conversation_history]

    try:
        # Call cognitive service to refine the intent
        result = await cognitive_service.refine_deployment(
            current_intent=request.current_intent,
            current_resources=[r.model_dump() for r in request.current_resources],
            user_message=request.message.strip(),
            conversation_history=conversation_context,
            repository_url=request.repository_url,
            branch=request.branch,
        )

        # Calculate updated cost estimate using live pricing API
        updated_resources = result.get("updated_resources", [])
        try:
            # Try to get user's DO token for live pricing
            do_token = None
            if user_uuid:
                do_credentials = await provider_service.get_decrypted_credentials(
                    user_id=str(user_uuid),
                    provider=ProviderType.DIGITALOCEAN,
                )
                if do_credentials:
                    do_token = do_credentials.get("do_token")

            # Calculate cost from actual resources with live pricing
            pricing_result = await calculate_proposal_total_cost_live(
                updated_resources,
                api_token=do_token,
            )
            # Add disclaimer based on pricing source
            disclaimer = (
                "Prices from DigitalOcean API. Actual costs may vary based on usage."
                if pricing_result.source in ("live_api", "cached_api")
                else "Estimated prices. Connect your DigitalOcean account for live pricing."
            )
            cost = {
                "monthly": pricing_result.monthly,
                "hourly": pricing_result.hourly,
                "currency": "USD",
                "source": pricing_result.source,
                "disclaimer": disclaimer,
                "breakdown": pricing_result.breakdown,
            }
        except Exception as e:
            logger.warning(f"Live pricing failed, using fallback: {e}")
            # Fallback: sum up monthly_cost_usd from resources
            total_monthly = sum(r.get("monthly_cost_usd", 0.0) for r in updated_resources)
            cost = {
                "monthly": round(total_monthly, 2),
                "hourly": round(total_monthly / 730, 4),
                "currency": "USD",
                "source": "resource_estimate",
                "disclaimer": "Estimated from resource specifications. Connect your DigitalOcean account for live pricing.",
            }

        # Terraform preview regeneration migrated to Context Lake + Terraform Agent.
        # Preview is generated on-demand during GitOps flow.
        terraform_preview = None

        # Regenerate ASCII diagram with updated intent
        ascii_diagram = None
        try:
            from src.diagrams.ascii_renderer import ascii_renderer

            updated_intent = DeploymentIntent(**result["updated_intent"])
            ascii_diagram = ascii_renderer.render(updated_intent)
        except Exception as e:
            logger.warning(f"Failed to regenerate ASCII diagram after refinement: {e}")

        return RefineIntentResponse(
            updated_intent=result["updated_intent"],
            updated_resources=[InfrastructureResource(**r) for r in updated_resources],
            intent_changes=[IntentChangeResponse(**c) for c in result.get("intent_changes", [])],
            resource_changes=[ResourceChangeResponse(**c) for c in result.get("resource_changes", [])],
            message=result.get("message", "Configuration updated."),
            estimated_cost=cost,
            validation_errors=result.get("validation_errors", []),
            terraform_preview=terraform_preview,
            ascii_diagram=ascii_diagram,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        logger.error(f"Refinement failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process refinement request. Please try again.",
        ) from e


class RefineStreamingMessage(BaseModel):
    """Message format for streaming refinement WebSocket."""

    message: str = Field(..., max_length=500)
    current_intent: dict[str, Any]
    current_resources: list[dict[str, Any]] = []
    conversation_history: list[dict[str, str]] | None = None
    repository_url: str
    branch: str = "main"


async def _send_post_refinement_artifacts(
    websocket: WebSocket,
    updated_intent: dict[str, Any],
    repository_url: str,
    branch: str,
) -> None:
    """Send ASCII diagram after refinement completes.

    Note: Terraform preview generation migrated to Context Lake + Terraform Agent.
    Preview is generated on-demand during GitOps flow.

    Args:
        websocket: WebSocket connection
        updated_intent: Updated deployment intent dict
        repository_url: Repository URL
        branch: Git branch
    """
    from src.diagrams.ascii_renderer import ascii_renderer

    intent_model = DeploymentIntent(**updated_intent)

    # Generate and send ASCII diagram
    with contextlib.suppress(Exception):
        diagram = ascii_renderer.render(intent_model)
        await websocket.send_json(
            {
                "type": "ascii_diagram",
                "diagram": diagram,
            }
        )


@router.websocket("/refine/ws")
async def refine_websocket(
    websocket: WebSocket,
) -> None:
    """WebSocket endpoint for streaming refinement with real-time AI responses.

    SECURITY: Authentication is performed via the first message after connection.
    Send auth message: {"type": "auth", "token": "<jwt_token>"}

    After authentication, send refinement requests:
    {
        "type": "refine",
        "message": "Add a PostgreSQL database",
        "current_intent": {...},
        "current_resources": [...],
        "repository_url": "owner/repo",
        "branch": "main"
    }

    The server streams responses:
    - {"type": "thinking", "content": "Analyzing..."}
    - {"type": "token", "content": "..."} (streamed tokens)
    - {"type": "complete", "result": {...}}
    - {"type": "error", "error": "..."}
    """
    from src.api.middleware.auth import resolve_user_uuid

    # Accept connection first, then authenticate via message
    await websocket.accept()

    # Wait for auth message (with 10 second timeout)
    try:
        auth_data = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=10.0,
        )
        if auth_data.get("type") != "auth" or not auth_data.get("token"):
            await websocket.close(code=4001, reason="Auth message required")
            return
        auth_token = auth_data["token"]
    except TimeoutError:
        await websocket.close(code=4001, reason="Auth timeout")
        return
    except Exception:
        await websocket.close(code=4001, reason="Invalid auth")
        return

    # Validate token
    try:
        payload = decode_token(auth_token)
    except Exception:
        await websocket.close(code=4001, reason="Invalid token")
        return

    # Resolve user
    user_uuid = await resolve_user_uuid(payload.sub)
    if not user_uuid:
        await websocket.close(code=4001, reason="User not found")
        return

    # Send auth success
    await websocket.send_json({"type": "auth_success"})

    try:
        while True:
            # Wait for refinement request
            try:
                data = await asyncio.wait_for(
                    websocket.receive_json(),
                    timeout=120.0,  # 2 minute timeout for idle
                )
            except TimeoutError:
                # Send heartbeat on timeout
                await websocket.send_json({"type": "heartbeat"})
                continue

            # Handle ping
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            # Handle refinement request
            if data.get("type") != "refine":
                await websocket.send_json(
                    {
                        "type": "error",
                        "error": "Invalid message type. Expected 'refine'.",
                    }
                )
                continue

            # Validate request
            try:
                request = RefineStreamingMessage(
                    message=data.get("message", ""),
                    current_intent=data.get("current_intent", {}),
                    current_resources=data.get("current_resources", []),
                    conversation_history=data.get("conversation_history"),
                    repository_url=data.get("repository_url", ""),
                    branch=data.get("branch", "main"),
                )
            except Exception as e:
                await websocket.send_json(
                    {
                        "type": "error",
                        "error": f"Invalid request format: {e}",
                    }
                )
                continue

            # Refinement response (non-streaming, agents handle generation)
            try:
                await websocket.send_json({"type": "thinking", "content": "Analyzing your request..."})

                result = await cognitive_service.refine_deployment(
                    current_intent=request.current_intent,
                    current_resources=request.current_resources,
                    user_message=request.message,
                    conversation_history=request.conversation_history,
                    repository_url=request.repository_url,
                    branch=request.branch,
                )

                await websocket.send_json({"type": "complete", "result": result})

                # Regenerate terraform preview and diagram on completion
                updated_intent = result.get("updated_intent")
                if updated_intent:
                    await _send_post_refinement_artifacts(
                        websocket, updated_intent, request.repository_url, request.branch
                    )

            except Exception as e:
                logger.error(f"Refinement error: {e}")
                await websocket.send_json(
                    {
                        "type": "error",
                        "error": "Failed to process refinement request.",
                    }
                )

    except Exception:
        pass  # Connection closed


@router.get("", response_model=list[DeploymentResponse])
async def list_deployments(
    status_filter: DeploymentStatus | None = Query(None, alias="status"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[DeploymentResponse]:
    """List user's deployments.

    Returns paginated list of deployments, optionally filtered by status.
    """
    # Resolve user_id to database UUID (current_user.user_id is "user_{github_id}" format)
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    deployments = await deployment_service.get_user_deployments(
        user_id=user_uuid,
        limit=limit,
        offset=offset,
    )

    # Filter by status if provided
    if status_filter:
        deployments = [d for d in deployments if d.status == status_filter]

    return [
        DeploymentResponse(
            id=str(d.id),
            repository_url=d.repository_url or "unknown",
            status=d.status,
            provider=d.provider,
            region=d.region,
            live_url=d.live_url,
            error_message=d.error_message,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )
        for d in deployments
    ]


@router.get("/{deployment_id}", response_model=DeploymentResponse)
async def get_deployment(
    deployment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> DeploymentResponse:
    """Get deployment details."""
    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    deployment = await deployment_service.get_deployment(deployment_id)

    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deployment not found",
        )

    # Verify ownership
    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    return DeploymentResponse(
        id=str(deployment.id),
        repository_url=deployment.repository_url or "unknown",
        status=deployment.status,
        provider=deployment.provider,
        region=deployment.region,
        live_url=deployment.live_url,
        error_message=deployment.error_message,
        created_at=deployment.created_at,
        updated_at=deployment.updated_at,
    )


@router.get("/{deployment_id}/logs", response_model=DeploymentLogResponse)
async def get_deployment_logs(
    deployment_id: str,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    log_type: str | None = Query(None),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> DeploymentLogResponse:
    """Get deployment logs.

    Requires authentication and verifies user owns the deployment.
    """
    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Verify deployment exists and user owns it
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deployment not found",
        )

    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    logs = await log_service.get_logs(
        deployment_id=deployment_id,
        limit=limit + 1,  # Fetch one extra to check for more
        offset=offset,
        log_type=LogType(log_type) if log_type else None,
    )

    has_more = len(logs) > limit
    if has_more:
        logs = logs[:limit]

    return DeploymentLogResponse(
        logs=[
            {
                "message": log.message,
                "log_type": log.log_type.value,
                "timestamp": log.timestamp.isoformat(),
                "metadata": log.metadata,
            }
            for log in logs
        ],
        total=len(logs),
        has_more=has_more,
    )


@router.get("/{deployment_id}/sbom")
async def get_deployment_sbom(
    deployment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Get SBOM for a deployment.

    T182 [US - Security Pipeline] - Returns presigned URL to download SBOM.

    Args:
        deployment_id: Deployment UUID
        current_user: Authenticated user

    Returns:
        SBOM download response with presigned URL
    """
    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Get deployment and verify ownership
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deployment {deployment_id} not found",
        )

    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this deployment's SBOM",
        )

    # Get SBOM from service
    sbom_service = get_sbom_service()
    response = await sbom_service.get_sbom(deployment_id)

    if not response:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="SBOM not found for this deployment",
        )

    return response


class TeardownResponse(BaseModel):
    """Response model for teardown operation."""

    status: str
    task_id: str | None = None
    message: str
    resources_to_destroy: list[dict[str, str]] = []


class BulkTeardownRequest(BaseModel):
    """Request model for bulk teardown."""

    deployment_ids: list[str]


class BulkTeardownResponse(BaseModel):
    """Response model for bulk teardown."""

    accepted: list[str]
    rejected: list[dict[str, str]]


@router.delete("/{deployment_id}", response_model=TeardownResponse)
async def delete_deployment(
    deployment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> TeardownResponse:
    """Delete/teardown a deployment.

    T165 [US6] - Starts an async teardown task to destroy the infrastructure.

    Args:
        deployment_id: Deployment UUID
        current_user: Authenticated user

    Returns:
        Teardown response with task ID
    """
    from src.workers.deployment_worker import destroy_task

    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Get deployment
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deployment {deployment_id} not found",
        )

    # Check ownership
    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this deployment",
        )

    # Check idempotency - reject if already destroying or destroyed
    if deployment.status == DeploymentStatus.DESTROYING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deployment is already being destroyed",
        )
    if deployment.status == DeploymentStatus.DESTROYED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deployment has already been destroyed",
        )

    # If no terraform state exists, there's no infrastructure to destroy
    # Just mark as destroyed immediately
    if not deployment.terraform_state_key:
        await deployment_service.update_deployment_status(deployment_id, DeploymentStatus.DESTROYED)
        logger.info(
            "Deployment marked as destroyed (no infrastructure was provisioned)",
            extra={
                "deployment_id": deployment_id,
                "user_id": current_user.user_id,
            },
        )
        return TeardownResponse(
            status="destroyed",
            task_id=None,
            message="Deployment deleted (no infrastructure to destroy)",
            resources_to_destroy=[],
        )

    # Update status to DESTROYING
    await deployment_service.update_deployment_status(deployment_id, DeploymentStatus.DESTROYING)

    # Queue destroy task
    task = destroy_task.delay(
        deployment_id=deployment_id,
        user_id=current_user.user_id,
        terraform_files={},  # Will be fetched from S3 in the task
        credentials={},  # Will be fetched from secure storage
    )

    logger.info(
        "Teardown queued",
        extra={
            "deployment_id": deployment_id,
            "task_id": task.id,
            "user_id": current_user.user_id,
        },
    )

    return TeardownResponse(
        status="destroying",
        task_id=task.id,
        message="Infrastructure teardown started",
        resources_to_destroy=[],  # Would be populated from Terraform state
    )


@router.post("/bulk-teardown", response_model=BulkTeardownResponse)
async def bulk_teardown(
    request: BulkTeardownRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> BulkTeardownResponse:
    """Teardown multiple deployments.

    T165 [US6] - Bulk teardown operation.

    Args:
        request: List of deployment IDs to teardown
        current_user: Authenticated user

    Returns:
        Lists of accepted and rejected deployment IDs
    """
    from src.workers.deployment_worker import destroy_task

    # Resolve user_id to database UUID once for all checks
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    accepted = []
    rejected = []

    for deployment_id in request.deployment_ids:
        try:
            # Get deployment
            deployment = await deployment_service.get_deployment(deployment_id)
            if not deployment:
                rejected.append({"id": deployment_id, "reason": "Not found"})
                continue

            # Check ownership
            if deployment.user_id != user_uuid:
                rejected.append({"id": deployment_id, "reason": "Not authorized"})
                continue

            # Check idempotency
            if deployment.status == DeploymentStatus.DESTROYING:
                rejected.append({"id": deployment_id, "reason": "Already destroying"})
                continue
            if deployment.status == DeploymentStatus.DESTROYED:
                rejected.append({"id": deployment_id, "reason": "Already destroyed"})
                continue

            # Update status and queue task
            await deployment_service.update_deployment_status(deployment_id, DeploymentStatus.DESTROYING)

            destroy_task.delay(
                deployment_id=deployment_id,
                user_id=current_user.user_id,
                terraform_files={},
                credentials={},
            )

            accepted.append(deployment_id)

        except Exception as e:
            rejected.append({"id": deployment_id, "reason": str(e)})

    logger.info(
        "Bulk teardown queued",
        extra={
            "accepted_count": len(accepted),
            "rejected_count": len(rejected),
            "user_id": current_user.user_id,
        },
    )

    return BulkTeardownResponse(accepted=accepted, rejected=rejected)


class CancelDeploymentResponse(BaseModel):
    """Response for deployment cancellation."""

    message: str
    deployment_id: str
    warning: str | None = None


@router.post("/{deployment_id}/cancel", response_model=CancelDeploymentResponse)
async def cancel_deployment(
    deployment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> CancelDeploymentResponse:
    """Cancel an in-progress deployment.

    Revokes the Celery task and updates the deployment status to failed.

    **Important**: If the deployment was in 'provisioning' or 'deploying' state,
    some cloud resources may have been partially created. The system will attempt
    to clean up, but you should verify in your cloud provider console that no
    orphaned resources remain (such as VMs, containers, or DNS records).

    A cleanup task is automatically triggered to remove any associated artifacts
    (Terraform state, plans, etc.) from storage.
    """
    from celery_config import app as celery_app
    from src.workers.cleanup_worker import cleanup_deployment_artifacts

    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Verify deployment belongs to user and is in cancellable state
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deployment not found",
        )

    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    cancellable_statuses = [
        DeploymentStatus.PENDING,
        DeploymentStatus.ANALYZING,
        DeploymentStatus.PROVISIONING,
        DeploymentStatus.DEPLOYING,
    ]

    if deployment.status not in cancellable_statuses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel deployment in {deployment.status.value} status",
        )

    # Determine if we need to warn about potential orphaned resources
    was_provisioning = deployment.status in [
        DeploymentStatus.PROVISIONING,
        DeploymentStatus.DEPLOYING,
    ]

    # Revoke the Celery task (terminate=True sends SIGTERM)
    celery_app.control.revoke(deployment_id, terminate=True, signal="SIGTERM")

    # Update deployment status to failed with cancellation message
    await deployment_service.update_deployment_status(
        deployment_id,
        status=DeploymentStatus.FAILED,
        error_message="Cancelled by user",
    )

    # Trigger cleanup task for artifacts (runs in background)
    cleanup_deployment_artifacts.delay(deployment_id)

    logger.info(
        f"Cancelled deployment {deployment_id} for user {current_user.user_id}",
        extra={
            "deployment_id": deployment_id,
            "user_id": current_user.user_id,
            "was_provisioning": was_provisioning,
        },
    )

    warning = None
    if was_provisioning:
        warning = (
            "Deployment was cancelled during provisioning. Some cloud resources may "
            "have been partially created. Please check your cloud provider console "
            f"({deployment.provider}) to verify no orphaned resources remain."
        )

    return CancelDeploymentResponse(
        message="Deployment cancelled",
        deployment_id=deployment_id,
        warning=warning,
    )


@router.post("/{deployment_id}/redeploy", response_model=TaskResponse)
async def redeploy(
    deployment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> TaskResponse:
    """Redeploy an existing deployment with the same configuration.

    Creates a new deployment using the configuration from the specified deployment.
    """
    from src.api.middleware.quota import get_quota_status
    from src.models.provider import ProviderType
    from src.services.provider_service import provider_service
    from src.workers.deployment_worker import redeploy_task

    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Fetch deployment
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deployment {deployment_id} not found",
        )

    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    # Check quota
    quota_status = await get_quota_status(user_uuid)
    if not quota_status.can_deploy:
        if quota_status.usage.current_deployments >= quota_status.limits.max_deployments:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Deployment quota exceeded",
            )
        if quota_status.usage.active_deployments >= quota_status.limits.max_concurrent_deployments:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Concurrent deployment limit exceeded",
            )

    # Get provider credentials
    try:
        provider_type = ProviderType(deployment.provider)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported provider: {deployment.provider}",
        ) from None

    credentials = await provider_service.get_decrypted_credentials(str(user_uuid), provider_type)
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provider credentials not found. Please configure credentials first.",
        )

    # Get GitHub App installation token for repository access
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication required",
        )

    installation = await github_service.get_installation_for_user(current_user.github_username)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed. Please install the GitHub App to redeploy.",
        )

    installation_id = installation["id"]
    access_token = await github_service.get_installation_access_token(installation_id)

    # Encrypt credentials before passing to Celery
    encrypted_credentials = encrypt_credentials(credentials)

    # Trigger redeploy task
    task = redeploy_task.delay(
        deployment_id=deployment_id,
        user_id=current_user.user_id,
        repository_url=deployment.repository_url or "",
        access_token=access_token,
        provider=deployment.provider,
        provider_credentials=encrypted_credentials,
        branch=deployment.branch or "main",
    )

    logger.info(
        f"Redeployment started for {deployment_id}",
        extra={
            "deployment_id": deployment_id,
            "task_id": task.id,
            "user_id": current_user.user_id,
        },
    )

    return TaskResponse(
        task_id=task.id,
        status="pending",
        message=f"Redeployment started for {deployment.repository_url}",
    )


# T156 [US5] - Rollback endpoints


class HistoryVersionResponse(BaseModel):
    """Response model for a history version."""

    version: int
    created_at: datetime
    commit_sha: str | None = None


class DeploymentHistoryResponse(BaseModel):
    """Response model for deployment history."""

    versions: list[HistoryVersionResponse]


class RollbackRequest(BaseModel):
    """Request model for rollback."""

    target_version: int


@router.get("/{deployment_id}/history", response_model=DeploymentHistoryResponse)
async def get_deployment_history(
    deployment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> DeploymentHistoryResponse:
    """Get deployment version history.

    T156 [US5] - Returns list of previous versions available for rollback.

    Args:
        deployment_id: Deployment UUID
        current_user: Authenticated user

    Returns:
        List of version summaries
    """
    from src.config.database import get_db

    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # First check deployment exists and user owns it
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deployment {deployment_id} not found",
        )

    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this deployment",
        )

    # Get history from database using raw asyncpg query
    async with get_db() as conn:
        rows = await conn.fetch(
            """
            SELECT version, created_at, commit_sha
            FROM deployment_history
            WHERE deployment_id = $1
            ORDER BY version DESC
            """,
            deployment_id,
        )

    return DeploymentHistoryResponse(
        versions=[
            HistoryVersionResponse(
                version=row["version"],
                created_at=row["created_at"],
                commit_sha=row["commit_sha"],
            )
            for row in rows
        ]
    )


@router.post("/{deployment_id}/rollback", response_model=TaskResponse)
async def rollback_deployment(
    deployment_id: str,
    request: RollbackRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> TaskResponse:
    """Rollback deployment to a previous version.

    T156 [US5] - Initiates rollback to specified version.

    Args:
        deployment_id: Deployment UUID
        request: Rollback request with target version
        current_user: Authenticated user

    Returns:
        Task response with rollback task ID
    """
    from src.config.database import get_db

    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Get deployment
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deployment {deployment_id} not found",
        )

    # Check ownership
    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to rollback this deployment",
        )

    # Check idempotency - reject if already rolling back
    if deployment.status == DeploymentStatus.ROLLING_BACK:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Deployment is already rolling back",
        )

    # Get the target version from history using raw asyncpg query
    async with get_db() as conn:
        history_row = await conn.fetchrow(
            """
            SELECT id, deployment_id, version, deployment_intent,
                   terraform_state_key, commit_sha, created_at, expires_at
            FROM deployment_history
            WHERE deployment_id = $1 AND version = $2
            """,
            deployment_id,
            request.target_version,
        )

    if not history_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Version {request.target_version} not found in deployment history",
        )

    # Get GitHub App installation access token
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication required",
        )

    installation = await github_service.get_installation_for_user(current_user.github_username)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed. Please install the GitHub App to rollback.",
        )

    installation_id = installation["id"]
    access_token = await github_service.get_installation_access_token(installation_id)

    # Queue rollback task
    # Note: credentials will be fetched from secure storage and encrypted before actual use
    task = rollback_task.delay(
        deployment_id=deployment_id,
        target_version=request.target_version,
        user_id=current_user.user_id,
        repository_url=deployment.repository_url or "",
        access_token=access_token,
        provider=deployment.provider,
        provider_credentials=encrypt_credentials({}),  # Encrypted empty dict placeholder
        previous_intent=history_row["deployment_intent"] or {},
        branch=deployment.branch or "main",
    )

    logger.info(
        "Rollback queued",
        extra={
            "deployment_id": deployment_id,
            "target_version": request.target_version,
            "task_id": task.id,
            "user_id": current_user.user_id,
        },
    )

    return TaskResponse(
        task_id=task.id,
        status="rolling_back",
        message=f"Rolling back to version {request.target_version}",
    )


# Constants for WebSocket heartbeat (NFR-011)
HEARTBEAT_INTERVAL = 30  # seconds
CLIENT_TIMEOUT = 90  # seconds


@router.websocket("/{deployment_id}/ws")
async def deployment_websocket(
    websocket: WebSocket,
    deployment_id: str,
    token: str | None = Query(default=None),
) -> None:
    """WebSocket endpoint for real-time deployment updates.

    Connect to receive live logs and status updates.
    Implements NFR-011: 30s heartbeat, 90s client timeout.

    SECURITY: Authentication is performed via the first message after connection.
    The token query parameter is deprecated and should not be used - it can leak
    through server logs, browser history, and referrer headers.

    After connecting, send: {"type": "auth", "token": "<jwt_token>"}
    """
    from src.api.middleware.auth import resolve_user_uuid

    # Accept connection first, then authenticate via message
    await websocket.accept()

    # SECURITY FIX: Prefer token from first message over query parameter.
    # Query parameter is deprecated but still supported for backwards compatibility.
    auth_token = token  # May be None if using message-based auth

    if not auth_token:
        # Wait for auth message (with 10 second timeout)
        try:
            auth_data = await asyncio.wait_for(
                websocket.receive_json(),
                timeout=10.0,
            )
            if auth_data.get("type") != "auth" or not auth_data.get("token"):
                await websocket.close(code=4001, reason="Auth message required")
                return
            auth_token = auth_data["token"]
        except TimeoutError:
            await websocket.close(code=4001, reason="Auth timeout")
            return
        except Exception:
            await websocket.close(code=4001, reason="Invalid auth")
            return

    # Validate token and get user info
    try:
        token_payload = decode_token(auth_token)
    except Exception:
        await websocket.close(code=4001)  # Unauthorized
        return

    # Resolve user_id to database UUID
    user_uuid = await resolve_user_uuid(token_payload.sub)
    if not user_uuid:
        await websocket.close(code=4001)  # User not found
        return

    # Verify user owns this deployment
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        await websocket.close(code=4004)  # Not found
        return

    if deployment.user_id != user_uuid:
        await websocket.close(code=4003)  # Forbidden
        return

    await websocket_manager.connect(deployment_id, websocket)

    # Track last client activity for timeout (NFR-011)
    last_client_activity = datetime.now(UTC)
    connection_closed = False

    async def send_heartbeat() -> None:
        """Send periodic heartbeat messages (NFR-011)."""
        nonlocal last_client_activity, connection_closed
        while not connection_closed:
            await asyncio.sleep(HEARTBEAT_INTERVAL)

            if connection_closed:
                return

            # Check for client timeout
            inactive_duration = datetime.now(UTC) - last_client_activity
            if inactive_duration > timedelta(seconds=CLIENT_TIMEOUT):
                logger.info(
                    f"Client timeout for deployment {deployment_id} (inactive {inactive_duration.total_seconds()}s)"
                )
                with contextlib.suppress(Exception):
                    await websocket.close(code=4008, reason="Client timeout")
                return

            try:
                await websocket.send_json(
                    {
                        "type": "heartbeat",
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                )
            except Exception:
                # Connection likely closed
                return

    heartbeat_task = asyncio.create_task(send_heartbeat())

    try:
        # Send existing logs
        logs = await log_service.get_logs(deployment_id)
        for log in logs:
            await websocket.send_json(
                {
                    "type": "log",
                    "line": log.message,
                    "log_type": log.log_type.value,
                    "timestamp": log.timestamp.isoformat(),
                }
            )

        # Keep connection alive and handle client messages
        while True:
            try:
                # Wait for client message with timeout
                data = await asyncio.wait_for(
                    websocket.receive_json(),
                    timeout=CLIENT_TIMEOUT,
                )
                # Update activity timestamp on any message
                last_client_activity = datetime.now(UTC)

                # Handle ping
                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})

            except TimeoutError:
                logger.info(f"Client inactive timeout for deployment {deployment_id}")
                await websocket.close(code=4008, reason="Client timeout")
                break
            except Exception:
                break

    finally:
        connection_closed = True
        heartbeat_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat_task
        await websocket_manager.disconnect(deployment_id, websocket)


def _create_fallback_intent(
    analysis,
    provider: CloudProvider,
    scaling_tier: ScalingTier,
) -> DeploymentIntent:
    """Create a fallback deployment intent when cognitive service is unavailable.

    Args:
        analysis: Repository analysis result
        provider: Target cloud provider
        scaling_tier: Target scaling tier

    Returns:
        Simple deployment intent based on analysis
    """
    return DeploymentIntent(
        version="1.0.0",
        project_type=analysis.project_type,
        cloud_provider=provider,
        region=get_default_region(provider),
        scaling_tier=scaling_tier,
        resources=ResourceSpec(
            cpu="1 vCPU",
            memory="512 MB",
            storage="10 GB",
        ),
        scaling=ScalingConfig(
            min_instances=1,
            max_instances=1,
            auto_scale=False,
        ),
        environment_variables=analysis.detected_env_vars,
        build_command=analysis.build_command or "npm run build",
        output_directory=analysis.output_directory,
    )


# =========================================================================
# GitOps PR Review Endpoints (Phase 4)
# =========================================================================


class PRFileResponse(BaseModel):
    """File changed in a PR."""

    filename: str
    status: str  # added, modified, removed
    additions: int
    deletions: int
    patch: str | None = None


class PlanOutputResponse(BaseModel):
    """Parsed Terraform plan output."""

    add: int
    change: int
    destroy: int
    raw: str


class PRReviewResponse(BaseModel):
    """Response for PR review details."""

    pr_number: int
    pr_url: str
    pr_title: str
    pr_status: str
    files: list[PRFileResponse]
    plan_output: PlanOutputResponse | None = None


class PRApproveResponse(BaseModel):
    """Response for PR approval."""

    success: bool
    merge_sha: str | None = None
    message: str


@router.get("/{deployment_id}/pr", response_model=PRReviewResponse)
async def get_deployment_pr(
    deployment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PRReviewResponse:
    """Get PR details for a GitOps deployment.

    Returns PR information, changed files, and Atlantis plan output.
    """
    from src.services.gitops_service import gitops_service

    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Get deployment
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deployment not found",
        )

    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    # Check if this is a GitOps deployment
    # Note: We check the database row for use_gitops since DeploymentRecord doesn't have it yet
    from uuid import UUID

    from src.repositories.deployment_repository import deployment_repository

    db_deployment = await deployment_repository.get_by_id(UUID(deployment_id))
    if not db_deployment or not db_deployment.get("use_gitops"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Not a GitOps deployment",
        )

    pr_number = db_deployment.get("pull_request_number")
    if not pr_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No PR associated with this deployment",
        )

    # Get GitHub App installation token for repository access
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication required",
        )

    installation = await github_service.get_installation_for_user(current_user.github_username)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed",
        )

    installation_id = installation["id"]
    access_token = await github_service.get_installation_access_token(installation_id)

    # Get repo full name from repository
    from src.config.database import get_db

    async with get_db() as conn:
        repo_row = await conn.fetchrow(
            "SELECT github_full_name FROM repositories WHERE id = $1",
            deployment.repository_id,
        )
    if not repo_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )
    repo_full_name = repo_row["github_full_name"]

    # Get PR details
    pr_details = await gitops_service.get_pr_details(
        repo_full_name=repo_full_name,
        pull_number=pr_number,
        access_token=access_token,
    )

    # Format files
    files = [
        PRFileResponse(
            filename=f["filename"],
            status=f["status"],
            additions=f["additions"],
            deletions=f["deletions"],
            patch=f.get("patch"),
        )
        for f in pr_details["files"]
    ]

    # Parse Atlantis plan from comments if available
    plan_output = None
    last_plan = db_deployment.get("last_plan_output")
    if last_plan:
        plan_output = _parse_plan_output(last_plan)

    return PRReviewResponse(
        pr_number=pr_number,
        pr_url=db_deployment.get("pull_request_url", ""),
        pr_title=pr_details["pr"]["title"],
        pr_status=pr_details["pr"]["state"],
        files=files,
        plan_output=plan_output,
    )


@router.post("/{deployment_id}/pr/approve", response_model=PRApproveResponse)
async def approve_deployment_pr(
    deployment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PRApproveResponse:
    """Approve and merge a GitOps deployment PR.

    This triggers Atlantis to run `terraform apply`.
    """
    from uuid import UUID

    from src.repositories.deployment_repository import deployment_repository
    from src.services.gitops_service import gitops_service

    # Resolve user_id to database UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Get deployment
    deployment = await deployment_service.get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deployment not found",
        )

    if deployment.user_id != user_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    # Get full deployment from DB for GitOps fields
    db_deployment = await deployment_repository.get_by_id(UUID(deployment_id))
    if not db_deployment or not db_deployment.get("use_gitops"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Not a GitOps deployment",
        )

    pr_number = db_deployment.get("pull_request_number")
    if not pr_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No PR associated with this deployment",
        )

    # Get GitHub App installation token
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GitHub authentication required",
        )

    installation = await github_service.get_installation_for_user(current_user.github_username)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed",
        )

    installation_id = installation["id"]
    access_token = await github_service.get_installation_access_token(installation_id)

    # Get repo full name
    from src.config.database import get_db

    async with get_db() as conn:
        repo_row = await conn.fetchrow(
            "SELECT github_full_name FROM repositories WHERE id = $1",
            deployment.repository_id,
        )
    if not repo_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )
    repo_full_name = repo_row["github_full_name"]

    try:
        # Check if PR is mergeable
        pr_details = await gitops_service.get_pr_details(
            repo_full_name=repo_full_name,
            pull_number=pr_number,
            access_token=access_token,
        )
        if pr_details.get("pr", {}).get("mergeable") is False:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="PR is not mergeable (conflicts or checks failed). Please review on GitHub.",
            )

        # Merge PR (triggers Atlantis apply)
        result = await gitops_service.approve_and_merge(
            repo_full_name=repo_full_name,
            pull_number=pr_number,
            access_token=access_token,
        )

        # Update deployment status
        await deployment_service.update_gitops_fields(
            deployment_id=deployment_id,
            pull_request_status=PullRequestStatus.MERGED.value,
        )
        await deployment_service.update_deployment_status(
            deployment_id=deployment_id,
            status=DeploymentStatus.DEPLOYING,
        )

        logger.info(
            f"PR #{pr_number} merged for deployment {deployment_id}",
            extra={
                "deployment_id": deployment_id,
                "pr_number": pr_number,
                "user_id": current_user.user_id,
            },
        )

        return PRApproveResponse(
            success=True,
            merge_sha=result.get("sha"),
            message="PR merged successfully. Atlantis will apply the changes.",
        )

    except Exception as e:
        logger.error(f"Failed to merge PR: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to merge PR: {sanitize_error(e, 'github')}",
        ) from e


def _parse_plan_output(plan_text: str) -> PlanOutputResponse:
    """Parse Terraform plan output to extract resource counts.

    Args:
        plan_text: Raw plan output text

    Returns:
        Parsed plan output with counts
    """
    import re

    add = 0
    change = 0
    destroy = 0

    # Look for the plan summary line
    # E.g., "Plan: 2 to add, 1 to change, 0 to destroy."
    match = re.search(
        r"Plan:\s*(\d+)\s*to add,\s*(\d+)\s*to change,\s*(\d+)\s*to destroy",
        plan_text,
    )
    if match:
        add = int(match.group(1))
        change = int(match.group(2))
        destroy = int(match.group(3))

    return PlanOutputResponse(
        add=add,
        change=change,
        destroy=destroy,
        raw=plan_text,
    )
