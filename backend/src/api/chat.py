"""
Chat API router for deployment-focused chat.

Provides endpoints for chat sessions, messages, and real-time streaming.
All chat interactions are deployment-focused.
"""

import asyncio
import json
import logging
import time
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel as PydanticBaseModel
from starlette.websockets import WebSocketState

from src.api.middleware.auth import CurrentUser, decode_token, resolve_user_uuid
from src.config.database import get_db
from src.config.settings import get_settings
from src.models.agent_session import AgentMode
from src.models.chat import (
    ChatMessage,
    ChatSession,
    ChatSessionCreate,
    ChatSessionList,
    ChatSessionUpdate,
    GenerateTitleResponse,
    MessageRole,
    SendMessageRequest,
    SendMessageResponse,
)
from src.models.deployment_plan import DeploymentPlan
from src.models.terraform_output import TerraformGenerationResult, TerraformOutput
from src.services.agents.orchestrator_agent import OrchestratorDeps, run_orchestrator
from src.services.agents.terraform_agent import TerraformAgentDeps, run_terraform_agent  # used by _generate_terraform
from src.services.chat_service import MAX_MESSAGES_PER_SESSION, chat_service
from src.services.chat_websocket import chat_websocket_manager
from src.services.cognitive_service import cognitive_service

# Context Lake imports for grounded Terraform generation
from src.services.context_lake import (
    ContextLake,
    DeploymentHistoryProvider,
    ProviderSchemaFetcher,
    RepositoryContextProvider,
    SchemaCache,
)
from src.services.github_service import github_service
from src.services.security.scrubber import SecretScrubber

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

# Rate limiting settings
RATE_LIMIT_MESSAGES = 50  # messages per hour
RATE_LIMIT_WINDOW = 3600  # 1 hour in seconds

# Message thresholds
MESSAGE_WARNING_THRESHOLD = 180  # Warn when approaching limit
FIRST_EXCHANGE_COUNT = 2  # User message + assistant response

# Background task tracking to prevent garbage collection
_background_tasks: set[asyncio.Task] = set()


class ChatRateLimiter:
    """Rate limiter for chat messages using Redis."""

    def __init__(self):
        self._redis: aioredis.Redis | None = None

    def _get_redis(self) -> aioredis.Redis:
        if self._redis is None:
            settings = get_settings()
            self._redis = aioredis.from_url(str(settings.redis_url))
        return self._redis

    async def check_rate_limit(self, user_id: str) -> tuple[bool, int]:
        """Check if user is within rate limit.

        Args:
            user_id: User ID string

        Returns:
            Tuple of (allowed, remaining_count)
        """
        try:
            redis = self._get_redis()
            key = f"chat_rate:{user_id}"

            # Get current count
            count_str = await redis.get(key)
            count = int(count_str) if count_str else 0

            if count >= RATE_LIMIT_MESSAGES:
                return False, 0

            # Increment and set expiry if new key
            pipe = redis.pipeline()
            pipe.incr(key)
            pipe.expire(key, RATE_LIMIT_WINDOW)
            await pipe.execute()

            return True, RATE_LIMIT_MESSAGES - count - 1

        except Exception as e:
            logger.warning(f"Rate limit check failed: {e}")
            # Allow on error to avoid blocking users
            return True, RATE_LIMIT_MESSAGES


rate_limiter = ChatRateLimiter()


async def check_rate_limit_dependency(current_user: CurrentUser) -> None:
    """FastAPI dependency for rate limiting."""
    allowed, _remaining = await rate_limiter.check_rate_limit(current_user.user_id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: {RATE_LIMIT_MESSAGES} messages per hour",
        )


async def get_repository_access_token(user_id: UUID, repository_id: UUID) -> tuple[str, str, str]:
    """Get GitHub App access token for a repository.

    Args:
        user_id: Database user UUID
        repository_id: Repository UUID

    Returns:
        Tuple of (access_token, repo_full_name, default_branch)

    Raises:
        HTTPException: If repository not found or access denied
    """
    async with get_db() as conn:
        # Get repository details
        row = await conn.fetchrow(
            """
            SELECT r.github_full_name, r.default_branch, u.github_id
            FROM repositories r
            JOIN users u ON r.user_id = u.id
            WHERE r.id = $1 AND r.user_id = $2
            """,
            repository_id,
            user_id,
        )

        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Repository not found",
            )

        github_full_name = row["github_full_name"]
        default_branch = row["default_branch"]
        github_id = row["github_id"]

    # Get GitHub App installation for this user
    installation = await github_service.get_installation_for_user_by_id(github_id)
    if not installation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GitHub App not installed for this user",
        )

    access_token = await github_service.get_installation_access_token(installation["id"])
    return access_token, github_full_name, default_branch


# =============================================================================
# Session Endpoints
# =============================================================================


@router.post("/sessions", response_model=ChatSession, status_code=status.HTTP_201_CREATED)
async def create_session(
    request: ChatSessionCreate,
    current_user: CurrentUser,
) -> ChatSession:
    """Create a new chat session for a repository."""
    # Resolve user UUID
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Validate repository ownership
    async with get_db() as conn:
        repo = await conn.fetchrow(
            "SELECT id FROM repositories WHERE id = $1 AND user_id = $2",
            request.repository_id,
            user_uuid,
        )
        if not repo:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Repository not found",
            )

    # Create session
    session = await chat_service.create_session(
        user_id=user_uuid,
        repository_id=request.repository_id,
        title=request.title,
    )

    return session


@router.get("/sessions", response_model=ChatSessionList)
async def list_sessions(
    current_user: CurrentUser,
    page: int = 1,
    per_page: int = 20,
) -> ChatSessionList:
    """List chat sessions for the current user."""
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    sessions, total = await chat_service.list_sessions(
        user_id=user_uuid,
        page=page,
        per_page=min(per_page, 100),
    )

    return ChatSessionList(
        sessions=sessions,
        total=total,
        page=page,
        per_page=per_page,
    )


@router.get("/sessions/{session_id}", response_model=ChatSession)
async def get_session(
    session_id: UUID,
    current_user: CurrentUser,
) -> ChatSession:
    """Get a chat session by ID."""
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    return session


@router.patch("/sessions/{session_id}", response_model=ChatSession)
async def update_session(
    session_id: UUID,
    request: ChatSessionUpdate,
    current_user: CurrentUser,
) -> ChatSession:
    """Update a chat session (e.g., title)."""
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    if request.title:
        session = await chat_service.update_session_title(
            session_id=session_id,
            title=request.title,
            user_id=user_uuid,
        )
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found",
            )
        return session

    # Return existing session if no updates
    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    return session


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: UUID,
    current_user: CurrentUser,
) -> None:
    """Delete a chat session and all its messages."""
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    deleted = await chat_service.delete_session(session_id, user_uuid)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )


# =============================================================================
# Message Endpoints
# =============================================================================


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessage])
async def get_messages(
    session_id: UUID,
    current_user: CurrentUser,
    limit: int = 100,
    offset: int = 0,
) -> list[ChatMessage]:
    """Get messages for a chat session."""
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Verify session ownership
    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    messages = await chat_service.get_messages(
        session_id=session_id,
        limit=min(limit, 200),
        offset=offset,
    )

    return messages


@router.post(
    "/sessions/{session_id}/messages",
    response_model=SendMessageResponse,
    dependencies=[Depends(check_rate_limit_dependency)],
)
async def send_message(
    session_id: UUID,
    request: SendMessageRequest,
    current_user: CurrentUser,
) -> SendMessageResponse:
    """Send a message and trigger AI response generation.

    The AI response will be streamed via WebSocket.
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Get session and verify ownership
    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # Check message limit
    count = await chat_service.count_messages(session_id)
    if count >= MAX_MESSAGES_PER_SESSION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Session has reached maximum message limit ({MAX_MESSAGES_PER_SESSION})",
        )

    # Warn if approaching limit
    if count >= MESSAGE_WARNING_THRESHOLD:
        logger.warning(f"Session {session_id} approaching message limit: {count}/{MAX_MESSAGES_PER_SESSION}")

    # Save user message
    user_message = await chat_service.add_message(
        session_id=session_id,
        role=MessageRole.USER,
        content=request.content,
    )

    # Trigger async response generation
    # Store task in set to prevent garbage collection (see RUF006)
    task = asyncio.create_task(
        _generate_response(
            session_id=session_id,
            user_uuid=user_uuid,
            repository_id=session.repository_id,
            user_message_content=request.content,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return SendMessageResponse(
        message_id=user_message.id,
        session_id=session_id,
        status="processing",
    )


async def _generate_response(
    session_id: UUID,
    user_uuid: UUID,
    repository_id: UUID | None,
    user_message_content: str,
) -> None:
    """Generate a response via the orchestrator agent.

    This runs as a background task after the HTTP response is sent.
    The orchestrator decides what to do: converse, build context,
    generate plan, generate terraform, or ask questions.
    """
    try:
        if not repository_id:
            await chat_websocket_manager.publish_error(
                str(session_id),
                "No repository associated with this session",
            )
            return

        access_token, repo_full_name, default_branch = await get_repository_access_token(user_uuid, repository_id)
        history = await chat_service.get_recent_messages_for_context(session_id)
        session = await chat_service.get_session(session_id, user_uuid)

        deps = OrchestratorDeps(
            session_id=session_id,
            user_uuid=user_uuid,
            repository_id=repository_id,
            access_token=access_token,
            repo_full_name=repo_full_name,
            default_branch=default_branch,
            message_history=history,
            session=session,
        )

        full_response = await run_orchestrator(deps, user_message_content)

        # Save message with any components the tools generated
        components = deps._pending_components or None
        assistant_message = await chat_service.add_message(
            session_id=session_id,
            role=MessageRole.ASSISTANT,
            content=full_response,
            components=components,
        )
        await chat_websocket_manager.publish_complete(
            str(session_id),
            str(assistant_message.id),
            full_response,
            components=components,
        )

        # Auto-generate title on first exchange
        message_count = await chat_service.count_messages(session_id)
        if message_count == FIRST_EXCHANGE_COUNT:
            await _auto_generate_title(session_id, user_message_content, full_response)

    except Exception as e:
        logger.exception(f"Error generating response for session {session_id}: {e}")
        await _publish_deployment_error(session_id, e)


class _SimplePolicyProvider:
    """Simplified policy provider that returns default policies.

    This is a temporary implementation that avoids SQLAlchemy dependencies.
    In the future, this should be replaced with an asyncpg-based provider
    that can fetch org-specific policies from the database.
    """

    async def get_policies(
        self,
        organization_id: str | None = None,  # noqa: ARG002 - unused for defaults
    ) -> list:
        """Return default platform security policies.

        Args:
            organization_id: Not used - returns defaults for all orgs

        Returns:
            List of default SecurityPolicy objects
        """
        from src.services.context_lake.base import SecurityPolicy

        return [
            SecurityPolicy(
                name="Required Tags",
                policy_type="required_tags",
                policy_json={
                    "tags": {
                        "managed_by": "fullrestore",
                    },
                },
            ),
            SecurityPolicy(
                name="Block Dangerous Resources",
                policy_type="blocked_resources",
                policy_json={
                    "resources": [
                        "aws_iam_user_login_profile",
                        "aws_iam_access_key",
                    ],
                    "reason": "Security risk - use IAM roles instead",
                },
            ),
        ]


async def _publish_deployment_error(session_id: UUID, error: Exception) -> None:
    """Publish a deployment error to WebSocket and save as message."""
    await chat_websocket_manager.publish_deployment_phase(
        str(session_id),
        "failed",
    )

    settings = get_settings()
    if settings.is_production:
        error_response = (
            "I encountered an error while generating the infrastructure. Please try again or rephrase your request."
        )
    else:
        sanitized_error = SecretScrubber.scrub(str(error))
        error_response = f"I encountered an error while generating the infrastructure: {sanitized_error}\n\nPlease try again or rephrase your request."
    await chat_websocket_manager.publish_token(str(session_id), error_response)

    assistant_message = await chat_service.add_message(
        session_id=session_id,
        role=MessageRole.ASSISTANT,
        content=error_response,
    )

    await chat_websocket_manager.publish_complete(
        str(session_id),
        str(assistant_message.id),
        error_response,
    )


async def _build_context_lake(
    analysis_service,
    repo_full_name: str,
    default_branch: str,
    access_token: str,
    user_uuid: UUID,
    provider: str = "digitalocean",
):
    """Build Context Lake with simplified providers for grounded generation."""
    schema_cache = SchemaCache(db_session=None)  # In-memory only
    schema_fetcher = ProviderSchemaFetcher(schema_cache)
    repo_provider = RepositoryContextProvider(analysis_service)
    history_provider = DeploymentHistoryProvider()
    policy_provider = _SimplePolicyProvider()

    context_lake = ContextLake(
        schema_fetcher=schema_fetcher,
        repo_provider=repo_provider,
        history_provider=history_provider,
        policy_provider=policy_provider,  # type: ignore[arg-type]
    )

    return await context_lake.build_context(
        provider=provider,
        repo_full_name=repo_full_name,
        branch=default_branch,
        access_token=access_token,
        user_id=str(user_uuid),
    )


def _build_plan_components(plan: DeploymentPlan) -> list[dict]:
    """Build Neo-style rich components for a DeploymentPlan.

    Creates:
    - plan_summary: Provider, cost, assumptions, risks
    - resource_preview: Planned resources
    - approval_gate: Gate for plan approval (gate_type: "plan")
    """
    components = []

    # Plan Summary
    monthly_cost = plan.estimated_monthly_cost or 0.0
    components.append(
        {
            "type": "plan_summary",
            "provider": plan.provider,
            "region": plan.region,
            "project_type": plan.project_type,
            "estimated_cost": {
                "monthly": monthly_cost,
                "hourly": round(monthly_cost / 730, 4) if monthly_cost else 0.0,
            },
            "resource_count": len(plan.resources_planned),
            "assumptions": plan.assumptions,
            "warnings": plan.risks,  # Plan has "risks"; frontend renders "warnings"
        }
    )

    # Resource Preview
    components.append(
        {
            "type": "resource_preview",
            "resources": [
                {
                    "type": r.split(".")[0] if "." in r else r,
                    "name": r.split(".")[-1] if "." in r else r,
                    "provider": plan.provider,
                }
                for r in plan.resources_planned
            ],
            "total_cost": monthly_cost,
        }
    )

    # Thought Trail
    if plan.reasoning:
        components.append(
            {
                "type": "thought_trail",
                "reasoning": plan.reasoning,
            }
        )

    return components


async def _generate_terraform(
    context,
    user_requirements: str,
) -> tuple[TerraformOutput, dict[str, str], dict]:
    """Run TerraformAgent and return (terraform, files, metadata)."""
    deps = TerraformAgentDeps(
        context=context,
        model_choice="sonnet",
        scaling_tier="starter",
        user_requirements=user_requirements,
        mode="PLAN",
    )

    result: TerraformGenerationResult = await run_terraform_agent(deps)

    if not result.success or not result.terraform:
        error_msgs = [e.message for e in result.errors] if result.errors else ["Unknown error"]
        raise RuntimeError(f"Terraform generation failed: {'; '.join(error_msgs)}")

    terraform = result.terraform
    terraform_files = terraform.to_file_dict()
    result_metadata = {
        "success": result.success,
        "model_used": result.model_used,
        "generation_time_ms": result.generation_time_ms,
        "reasoning": terraform.reasoning,
        "estimated_cost": terraform.estimated_cost,
        "resources_created": terraform.resources_created,
        "warnings": terraform.warnings,
    }

    return terraform, terraform_files, result_metadata


def _build_terraform_components(
    terraform: TerraformOutput,
    terraform_files: dict[str, str],
    provider: str = "digitalocean",
) -> list[dict]:
    """Build Neo-style rich components for Terraform generation result."""

    components = []

    # 1. Plan Summary Card
    monthly_cost = terraform.total_monthly_cost or 0.0
    components.append(
        {
            "type": "plan_summary",
            "provider": provider,
            "estimated_cost": {
                "monthly": monthly_cost,
                "hourly": round(monthly_cost / 730, 4) if monthly_cost else 0.0,
            },
            "resource_count": terraform.resource_count,
            "warnings": terraform.warnings or [],
        }
    )

    # 2. File Changes Card
    file_changes = []
    total_lines = 0
    for filename, content in terraform_files.items():
        line_count = content.count("\n") + 1
        total_lines += line_count
        file_changes.append(
            {
                "path": filename,
                "content": content,
                "language": "hcl",
                "change_type": "added",
            }
        )

    components.append(
        {
            "type": "file_changes",
            "files": file_changes,
            "total_lines": total_lines,
        }
    )

    # 3. Resource Preview Card
    components.append(
        {
            "type": "resource_preview",
            "resources": [
                {
                    "type": r.split(".")[0] if "." in r else r,
                    "name": r.split(".")[-1] if "." in r else r,
                    "provider": provider,
                }
                for r in terraform.resources_created
            ],
            "total_cost": monthly_cost,
        }
    )

    # 4. Thought Trail
    if terraform.reasoning:
        components.append(
            {
                "type": "thought_trail",
                "reasoning": terraform.reasoning,
            }
        )

    # 5. Approval Gate (terraform approval → PR creation)
    components.append(
        {
            "type": "approval_gate",
            "gate_type": "terraform",
            "status": "pending",
        }
    )

    return components


async def _auto_generate_title(
    session_id: UUID,
    user_message: str,
    assistant_response: str,
) -> None:
    """Auto-generate a title for a new session."""
    try:
        title = await cognitive_service.generate_chat_title(
            user_message=user_message,
            assistant_response=assistant_response,
        )
        await chat_service.update_session_title(session_id, title)

        # Publish title update to connected clients for real-time sidebar update
        await chat_websocket_manager.publish_session_title_update(
            str(session_id),
            title,
        )

        logger.info(f"Auto-generated title for session {session_id}: {title}")
    except Exception as e:
        logger.warning(f"Failed to auto-generate title: {e}")


@router.post("/sessions/{session_id}/generate-title", response_model=GenerateTitleResponse)
async def generate_title(
    session_id: UUID,
    current_user: CurrentUser,
) -> GenerateTitleResponse:
    """Manually trigger title generation for a session."""
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # Get first messages for title generation
    messages = await chat_service.get_messages(session_id, limit=2)
    if len(messages) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Need at least one exchange to generate title",
        )

    user_message = next((m for m in messages if m.role == MessageRole.USER), None)
    assistant_message = next((m for m in messages if m.role == MessageRole.ASSISTANT), None)

    if not user_message or not assistant_message:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Need both user and assistant messages to generate title",
        )

    title = await cognitive_service.generate_chat_title(
        user_message=user_message.content,
        assistant_response=assistant_message.content,
    )

    await chat_service.update_session_title(session_id, title)

    return GenerateTitleResponse(title=title)


# =============================================================================
# Agent Mode and Approval Endpoints
# =============================================================================


class SetModeRequest(PydanticBaseModel):
    """Request to set agent mode."""

    mode: AgentMode


class SetModeResponse(PydanticBaseModel):
    """Response after setting agent mode."""

    session_id: str
    mode: AgentMode
    message: str


class ApprovalResponse(PydanticBaseModel):
    """Response after approving a proposal."""

    session_id: str
    deployment_id: str
    status: str
    message: str


@router.post("/sessions/{session_id}/mode", response_model=SetModeResponse)
async def set_session_mode(
    session_id: UUID,
    request: SetModeRequest,
    current_user: CurrentUser,
) -> SetModeResponse:
    """Set the agent mode for a chat session.

    PLAN mode: Can plan and preview infrastructure changes
    APPLY mode: Can actually deploy and modify infrastructure
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Persist agent mode to database (also verifies session ownership)
    updated_session = await chat_service.set_agent_mode(
        session_id=session_id,
        agent_mode=request.mode,
        user_id=user_uuid,
    )

    if not updated_session:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update agent mode",
        )

    logger.info(
        f"Set session {session_id} agent mode to {request.mode.value}",
        extra={"user_id": str(user_uuid)},
    )

    # Notify connected clients
    await chat_websocket_manager.publish_agent_status(
        str(session_id),
        status="mode_changed",
        phase=None,
        message=f"Agent mode set to {request.mode.value}",
    )

    return SetModeResponse(
        session_id=str(session_id),
        mode=request.mode,
        message=f"Session mode set to {request.mode.value}",
    )


class ApprovalRequest(PydanticBaseModel):
    """Optional request body for approving with credentials."""

    credentials: dict[str, str] | None = None


async def _resolve_provider_credentials(
    session_id: UUID,
    user_uuid: UUID,
    provider: str,
    request_credentials: dict[str, str] | None,
) -> dict[str, str]:
    """Resolve provider credentials from saved settings or request body.

    Tries saved credentials first, falls back to request-provided credentials.
    Publishes a WebSocket credential request and raises HTTP 400 if none found.
    """
    from src.models.provider import ProviderType
    from src.services.provider_service import provider_service

    provider_type = ProviderType(provider)

    saved_creds = await provider_service.get_decrypted_credentials(user_uuid, provider_type)
    if saved_creds:
        logger.info(f"Using saved {provider} credentials for session {session_id}")
        return saved_creds

    if request_credentials:
        logger.info(f"Using request credentials for session {session_id}")
        return request_credentials

    required_fields = ["do_token"] if provider == "digitalocean" else ["api_token"]
    await chat_websocket_manager.publish_credential_request(
        str(session_id),
        provider,
        required_fields,
    )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"No {provider} credentials available. Add credentials in Settings > Providers.",
    )


@router.post("/sessions/{session_id}/approve", response_model=ApprovalResponse)
async def approve_proposal(
    session_id: UUID,
    current_user: CurrentUser,
    request: ApprovalRequest | None = None,
) -> ApprovalResponse:
    """Approve the current infrastructure proposal for deployment.

    Context Lake v2: Uses pre-generated Terraform files stored in session.
    No regeneration needed - directly creates PR with stored files.
    Multi-provider support: detects provider from terraform_result, looks up credentials.
    """
    from src.services.deployment_service import deployment_service
    from src.utils.credential_encryption import encrypt_credentials
    from src.workers.chat_deployment_task import deploy_from_chat_task

    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Verify session ownership and get session
    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # Guard: must be in terraform_generated phase (or legacy flow with no phase)
    if session.chat_flow_phase == "plan_generated":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Approve the deployment plan first before creating a PR.",
        )

    # Guard against duplicate approvals (race condition)
    if session.plan_approved:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This plan has already been approved and is being deployed.",
        )

    # Context Lake v2: Check for pre-generated Terraform files
    # Fall back to legacy current_intent for backward compatibility
    has_terraform = session.terraform_files and session.terraform_result
    has_legacy_intent = session.current_intent is not None

    if not has_terraform and not has_legacy_intent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No deployment plan available. Send a deployment request first.",
        )

    # Get repository info
    if not session.repository_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No repository associated with this session.",
        )

    _access_token, repo_full_name, default_branch = await get_repository_access_token(user_uuid, session.repository_id)

    # Determine provider from terraform_result or legacy intent
    provider = "digitalocean"
    if has_terraform and session.terraform_result:
        provider = "digitalocean"
    elif has_legacy_intent and session.current_intent:
        provider = session.current_intent.get("provider", "digitalocean")

    # Resolve and encrypt credentials
    credentials = await _resolve_provider_credentials(
        session_id, user_uuid, provider, request.credentials if request else None
    )
    encrypted_credentials = encrypt_credentials(credentials)

    # Context Lake v2: Pass pre-generated Terraform files to skip regeneration
    terraform_files_json = None
    if has_terraform and session.terraform_files:
        terraform_files_json = json.dumps(session.terraform_files)
        logger.info(f"Using pre-generated Terraform files for session {session_id}")

    # Create deployment record in DB so the webhook can find it after PR merge
    deployment_record = await deployment_service.create_deployment(
        user_id=user_uuid,
        repository_id=session.repository_id,
        provider=provider,
        deployment_intent=session.current_intent or {},
    )
    deployment_id = str(deployment_record.id)

    # Queue GitOps deployment task
    task = deploy_from_chat_task.delay(
        session_id=str(session_id),
        user_id=str(user_uuid),
        repository_url=repo_full_name,
        branch=default_branch,
        provider=provider,
        provider_credentials=encrypted_credentials,
        intent_json=json.dumps(session.current_intent) if session.current_intent else "{}",
        target_repository=session.target_repository or repo_full_name,
        terraform_files_json=terraform_files_json,
        deployment_id=deployment_id,
    )

    logger.info(
        f"GitOps deployment started from chat session {session_id}",
        extra={
            "task_id": task.id,
            "user_id": str(user_uuid),
            "has_terraform": has_terraform,
        },
    )

    phase_message = (
        "Creating pull request with infrastructure..."
        if has_terraform
        else "Generating infrastructure configuration..."
    )
    await chat_websocket_manager.publish_deployment_phase(
        str(session_id),
        "generating",
        phase_message,
    )

    return ApprovalResponse(
        session_id=str(session_id),
        deployment_id=deployment_id,
        status="generating",
        message="Deployment started. A pull request will be created for review.",
    )


class ApprovePlanResponse(PydanticBaseModel):
    """Response after approving a deployment plan."""

    session_id: str
    status: str
    message: str


@router.post("/sessions/{session_id}/approve-plan", response_model=ApprovePlanResponse)
async def approve_plan(
    session_id: UUID,
    current_user: CurrentUser,
) -> ApprovePlanResponse:
    """Approve the deployment plan and trigger Terraform generation (Phase 1 → Phase 2).

    Validates that the session is in 'plan_generated' phase, then triggers
    TerraformAgent as a background task. The generated Terraform will be
    published via WebSocket.
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    if session.chat_flow_phase != "plan_generated":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No deployment plan to approve. Send a deployment request first.",
        )

    if not session.current_intent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Plan data not found in session.",
        )

    if not session.repository_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No repository associated with this session.",
        )

    # Trigger orchestrator with plan approval context
    task = asyncio.create_task(
        _generate_response(
            session_id=session_id,
            user_uuid=user_uuid,
            repository_id=session.repository_id,
            user_message_content="[PLAN_APPROVED] The user has approved the deployment plan. Generate Terraform configuration now.",
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return ApprovePlanResponse(
        session_id=str(session_id),
        status="generating_terraform",
        message="Plan approved. Generating Terraform configuration...",
    )


class CredentialsRequest(PydanticBaseModel):
    """Request to submit credentials during deployment."""

    provider: str
    credentials: dict[str, str]


class CredentialsResponse(PydanticBaseModel):
    """Response after submitting credentials."""

    session_id: str
    status: str
    message: str


@router.post("/sessions/{session_id}/credentials", response_model=CredentialsResponse)
async def submit_credentials(
    session_id: UUID,
    request: CredentialsRequest,
    current_user: CurrentUser,
) -> CredentialsResponse:
    """Submit credentials for a provider during deployment.

    Saves credentials and retries the deployment if one was pending.
    """
    from src.models.provider import ProviderType
    from src.services.provider_service import provider_service

    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Verify session ownership
    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    # Save credentials
    try:
        provider_type = ProviderType(request.provider)
        await provider_service.save_credentials(
            user_id=user_uuid,
            provider_type=provider_type,
            credentials=request.credentials,
        )
        logger.info(f"Credentials saved for {request.provider} during session {session_id}")
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid provider: {request.provider}",
        ) from e

    # Clear the credential request
    await chat_websocket_manager.publish_agent_status(
        str(session_id),
        status="credentials_saved",
        phase=None,
        message=f"Credentials saved for {request.provider}. Resuming deployment.",
    )

    return CredentialsResponse(
        session_id=str(session_id),
        status="saved",
        message=f"Credentials saved for {request.provider}. Please approve the proposal again to continue deployment.",
    )


# =============================================================================
# Agent Interactive Endpoints (Question/Answer, Tool Approval)
# =============================================================================


class AnswerQuestionRequest(PydanticBaseModel):
    """Request to answer an agent question or structured decision."""

    question_id: str
    answer: str
    decision_type: str | None = None  # If set, routes to decision handler


class AnswerQuestionResponse(PydanticBaseModel):
    """Response after answering an agent question."""

    session_id: str
    status: str
    message: str


@router.post("/sessions/{session_id}/answer", response_model=AnswerQuestionResponse)
async def answer_question(
    session_id: UUID,
    request: AnswerQuestionRequest,
    current_user: CurrentUser,
) -> AnswerQuestionResponse:
    """Answer a clarifying question from the agent.

    This resumes the agent's agentic loop with the user's response.
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Verify session ownership
    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    logger.info(
        f"Question answered for session {session_id}",
        extra={"user_id": str(user_uuid), "question_id": request.question_id},
    )

    def _spawn_response(message_content: str) -> None:
        """Spawn a background task to generate an agent response."""
        task = asyncio.create_task(
            _generate_response(
                session_id=session_id,
                user_uuid=user_uuid,
                repository_id=session.repository_id,
                user_message_content=message_content,
            )
        )
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

    # Route plan approval decisions
    if request.decision_type == "plan_approval" and request.answer == "approve":
        if session.chat_flow_phase != "plan_generated":
            raise HTTPException(status_code=400, detail="No plan to approve.")
        if not session.repository_id:
            raise HTTPException(status_code=400, detail="No repository associated.")

        await chat_service.add_message(
            session_id=session_id,
            role=MessageRole.USER,
            content="Approve the deployment plan and generate Terraform.",
        )
        _spawn_response("[PLAN_APPROVED] The user has approved the deployment plan. Generate Terraform configuration now.")

        return AnswerQuestionResponse(
            session_id=str(session_id),
            status="approved",
            message="Plan approved. Generating Terraform...",
        )

    # Default: treat as a regular answer (freeform or modify)
    await chat_service.add_message(
        session_id=session_id,
        role=MessageRole.USER,
        content=request.answer,
    )
    _spawn_response(request.answer)

    return AnswerQuestionResponse(
        session_id=str(session_id),
        status="answered",
        message="Answer received. Agent continuing.",
    )


class ToolApprovalRequest(PydanticBaseModel):
    """Request to approve or reject a tool execution."""

    approval_id: str
    approved: bool


class ToolApprovalResponse(PydanticBaseModel):
    """Response after tool approval decision."""

    session_id: str
    status: str
    message: str


@router.post("/sessions/{session_id}/approve-tool", response_model=ToolApprovalResponse)
async def approve_tool(
    session_id: UUID,
    request: ToolApprovalRequest,
    current_user: CurrentUser,
) -> ToolApprovalResponse:
    """Approve or reject a pending tool execution.

    Some tools (like terraform_apply) require explicit user approval.
    """
    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Verify session ownership
    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    logger.info(
        f"Tool approval {'granted' if request.approved else 'denied'} for session {session_id}",
        extra={"user_id": str(user_uuid), "approval_id": request.approval_id},
    )

    if request.approved:
        # TODO: Resume tool execution
        # For now, send user message indicating approval
        await chat_service.add_message(
            session_id=session_id,
            role=MessageRole.USER,
            content="Yes, proceed with the operation.",
        )

        # Trigger continued execution
        task = asyncio.create_task(
            _generate_response(
                session_id=session_id,
                user_uuid=user_uuid,
                repository_id=session.repository_id,
                user_message_content="Yes, proceed with the operation.",
            )
        )
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

        return ToolApprovalResponse(
            session_id=str(session_id),
            status="approved",
            message="Tool execution approved. Proceeding.",
        )
    else:
        await chat_websocket_manager.publish_deployment_phase(
            str(session_id),
            "idle",
            "Tool execution cancelled by user.",
        )
        return ToolApprovalResponse(
            session_id=str(session_id),
            status="rejected",
            message="Tool execution cancelled.",
        )


# =============================================================================
# WebSocket Endpoint
# =============================================================================


# WebSocket message rate limiting
WS_MESSAGE_RATE_LIMIT = 30  # messages per minute
WS_MESSAGE_RATE_WINDOW = 60  # seconds


async def _authenticate_websocket(
    websocket: WebSocket,
    session_id: UUID,
) -> bool:
    """Authenticate a WebSocket connection via token message and verify session ownership.

    Waits for an auth message containing a JWT, validates the token, resolves the
    user, and confirms they own the session. Closes the socket with an appropriate
    error code on any failure.

    Returns True if authentication succeeded, False otherwise.
    """
    # Wait for auth message (with 10 second timeout)
    try:
        auth_data_str = await asyncio.wait_for(
            websocket.receive_text(),
            timeout=10.0,
        )
        auth_data = json.loads(auth_data_str)
        if auth_data.get("type") != "auth" or not auth_data.get("token"):
            await websocket.close(code=4001, reason="Auth message required")
            return False
        auth_token = auth_data["token"]
    except TimeoutError:
        await websocket.close(code=4001, reason="Auth timeout")
        return False
    except Exception:
        await websocket.close(code=4001, reason="Invalid auth")
        return False

    # Validate token
    try:
        payload = decode_token(auth_token)
        if payload.type != "access":
            await websocket.close(code=4001, reason="Invalid token type")
            return False
    except Exception:
        await websocket.close(code=4001, reason="Invalid token")
        return False

    # Resolve user and verify session ownership
    user_uuid = await resolve_user_uuid(payload.sub)
    if not user_uuid:
        await websocket.close(code=4001, reason="User not found")
        return False

    session = await chat_service.get_session(session_id, user_uuid)
    if not session:
        await websocket.close(code=4004, reason="Session not found")
        return False

    return True


@router.websocket("/sessions/{session_id}/ws")
async def chat_websocket(
    websocket: WebSocket,
    session_id: UUID,
) -> None:
    """WebSocket endpoint for real-time chat streaming.

    SECURITY: Authentication is performed via the first message after connection.
    Send auth message: {"type": "auth", "token": "<jwt_token>"}

    Rate limiting: Max 30 messages per minute per connection.
    """
    await websocket.accept()

    if not await _authenticate_websocket(websocket, session_id):
        return

    # Register with WebSocket manager
    await chat_websocket_manager.connect(str(session_id), websocket)

    # Rate limiting state for this connection
    message_timestamps: list[float] = []

    try:
        while True:
            try:
                data = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=60.0,
                )

                # Rate limit messages per connection
                now = time.time()
                message_timestamps[:] = [t for t in message_timestamps if now - t < WS_MESSAGE_RATE_WINDOW]

                if len(message_timestamps) >= WS_MESSAGE_RATE_LIMIT:
                    logger.warning(f"WebSocket rate limit exceeded for session {session_id}")
                    await websocket.send_text('{"type": "error", "error": "Rate limit exceeded"}')
                    continue

                message_timestamps.append(now)

                # Handle ping messages
                try:
                    msg = json.loads(data)
                    if msg.get("type") == "ping":
                        await websocket.send_text('{"type": "pong"}')
                except (json.JSONDecodeError, TypeError):
                    pass

            except TimeoutError:
                if websocket.client_state == WebSocketState.CONNECTED:
                    await chat_websocket_manager.send_heartbeat(str(session_id))

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"WebSocket error for session {session_id}: {e}")
    finally:
        await chat_websocket_manager.disconnect(str(session_id), websocket)
