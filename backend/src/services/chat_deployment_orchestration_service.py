"""Shared orchestration helpers for chat and Codex deployment approval flows."""

from __future__ import annotations

import contextlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.config.database import get_db
from src.models.deployment import DeploymentStatus
from src.models.provider import ProviderType
from src.services.chat_service import chat_service
from src.services.chat_websocket import chat_websocket_manager
from src.services.deployment_service import deployment_service
from src.services.github_service import github_service
from src.services.provider_service import provider_service
from src.services.security.scrubber import SecretScrubber
from src.utils.credential_encryption import encrypt_credentials

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from uuid import UUID

PLAN_APPROVED_TURN_CONTENT = (
    "[PLAN_APPROVED] The user has approved the deployment plan. Generate Terraform configuration now."
)


def _has_write_permission(permission: str | None) -> bool:
    """Check whether a GitHub App permission level allows writes."""
    return permission in {"write", "admin"}


@dataclass
class ChatDeploymentOrchestrationError(Exception):
    """Typed error for shared chat/Codex deployment orchestration."""

    code: str
    message: str


@dataclass
class DeploymentCreatePRResult:
    """Result payload for chat/Codex deployment PR creation."""

    session_id: UUID
    deployment_id: UUID
    status: str
    message: str


class ChatDeploymentOrchestrationService:
    """Shared orchestration logic reused by chat REST and Codex RPC paths."""

    async def _clear_retryable_active_deployment_lock(
        self,
        session,
        user_uuid: UUID,
    ):
        """Clear approval lock when the linked active deployment is terminal/failed."""
        if not session.active_deployment_id:
            return session

        deployment = await deployment_service.get_deployment(session.active_deployment_id)
        if not deployment:
            return session
        if deployment.user_id != user_uuid:
            return session

        if deployment.status not in {DeploymentStatus.FAILED, DeploymentStatus.DESTROYED}:
            return session

        logger.info(
            "Clearing failed active deployment lock for retry",
            extra={
                "session_id": str(session.id),
                "deployment_id": str(deployment.id),
                "user_id": str(user_uuid),
                "deployment_status": deployment.status.value,
            },
        )
        cleared = await chat_service.clear_plan_approval(session.id, user_uuid)
        if not cleared:
            return session
        refreshed = await chat_service.set_active_deployment(
            session_id=session.id,
            deployment_id=None,
            user_id=user_uuid,
        )
        return refreshed or cleared

    async def _get_existing_approved_deployment_result(
        self,
        session,
        user_uuid: UUID,
    ) -> DeploymentCreatePRResult | None:
        """Return an idempotent response when a deployment is already in progress."""
        if not session.active_deployment_id:
            return None

        deployment = await deployment_service.get_deployment(session.active_deployment_id)
        if not deployment:
            return None
        if deployment.user_id != user_uuid:
            return None

        status = deployment.status
        message = "Deployment request is already queued."
        if status == DeploymentStatus.PENDING_REVIEW:
            message = "A pull request is already created and awaiting review."
        elif status == DeploymentStatus.DEPLOYING:
            message = "Deployment is currently being applied."
        elif status == DeploymentStatus.LIVE:
            message = "Deployment is already live."

        return DeploymentCreatePRResult(
            session_id=session.id,
            deployment_id=deployment.id,
            status=status.value,
            message=message,
        )

    async def validate_plan_approval(
        self,
        session_id: UUID,
        user_uuid: UUID,
    ):
        """Validate that a session is ready for plan approval."""
        session = await chat_service.get_session(session_id, user_uuid)
        if not session:
            raise ChatDeploymentOrchestrationError("not_found", "Session not found")

        if session.chat_flow_phase != "plan_generated":
            raise ChatDeploymentOrchestrationError(
                "bad_request",
                "No deployment plan to approve. Send a deployment request first.",
            )

        if not session.current_intent:
            raise ChatDeploymentOrchestrationError(
                "bad_request",
                "Plan data not found in session.",
            )

        if not session.repository_id:
            raise ChatDeploymentOrchestrationError(
                "bad_request",
                "No repository associated with this session.",
            )

        return session

    async def create_deployment_pr_from_session(
        self,
        session_id: UUID,
        user_uuid: UUID,
        request_credentials: dict[str, str] | None = None,
    ) -> DeploymentCreatePRResult:
        """Create deployment record and queue GitOps PR creation from a chat session."""
        from src.workers.chat_deployment_task import deploy_from_chat_task

        session = await chat_service.get_session(session_id, user_uuid)
        if not session:
            raise ChatDeploymentOrchestrationError("not_found", "Session not found")

        if session.chat_flow_phase == "plan_generated":
            raise ChatDeploymentOrchestrationError(
                "bad_request",
                "Approve the deployment plan first before creating a PR.",
            )

        if session.plan_approved:
            session = await self._clear_retryable_active_deployment_lock(session, user_uuid)
            if session.plan_approved:
                existing = await self._get_existing_approved_deployment_result(session, user_uuid)
                if existing:
                    logger.info(
                        "Reusing existing approved deployment request",
                        extra={
                            "session_id": str(session_id),
                            "deployment_id": str(existing.deployment_id),
                            "user_id": str(user_uuid),
                            "status": existing.status,
                        },
                    )
                    return existing

                approved_at = session.plan_approved_at
                if isinstance(approved_at, datetime) and datetime.now(UTC) - approved_at >= timedelta(minutes=2):
                    logger.warning(
                        "Clearing stale plan approval lock without active deployment",
                        extra={
                            "session_id": str(session_id),
                            "user_id": str(user_uuid),
                            "approved_at": approved_at.isoformat(),
                        },
                    )
                    session = await chat_service.clear_plan_approval(session_id, user_uuid)
                    if not session:
                        raise ChatDeploymentOrchestrationError("not_found", "Session not found")
                else:
                    raise ChatDeploymentOrchestrationError(
                        "conflict",
                        "This plan has already been approved and is being deployed.",
                    )

            if not session or session.plan_approved:
                raise ChatDeploymentOrchestrationError(
                    "conflict",
                    "This plan has already been approved and is being deployed.",
                )

        has_terraform = bool(session.terraform_files and session.terraform_result)
        has_legacy_intent = session.current_intent is not None
        if not has_terraform and not has_legacy_intent:
            raise ChatDeploymentOrchestrationError(
                "bad_request",
                "No deployment plan available. Send a deployment request first.",
            )

        if not session.repository_id:
            raise ChatDeploymentOrchestrationError(
                "bad_request",
                "No repository associated with this session.",
            )

        provider = "digitalocean"
        if has_legacy_intent and session.current_intent:
            provider = str(session.current_intent.get("provider", "digitalocean"))

        credentials = await self._resolve_provider_credentials(
            session_id=session_id,
            user_uuid=user_uuid,
            provider=provider,
            request_credentials=request_credentials,
        )

        target_repository = session.target_repository or None

        # Validate repository GitHub App access before locking approval state.
        _access_token, repo_full_name, default_branch = await self._get_repository_access_token(
            user_id=user_uuid,
            repository_id=session.repository_id,
            target_repository=target_repository,
        )

        # Atomic claim to prevent duplicate PR creation under retries/races.
        approved_session = await chat_service.mark_plan_approved_if_unset(session_id, user_uuid)
        if not approved_session:
            raise ChatDeploymentOrchestrationError(
                "conflict",
                "This plan has already been approved and is being deployed.",
            )

        deployment_record = None
        try:
            encrypted_credentials = encrypt_credentials(credentials)

            terraform_files_json = None
            if has_terraform and session.terraform_files:
                terraform_files_json = json.dumps(session.terraform_files)

            deployment_record = await deployment_service.create_deployment(
                user_id=user_uuid,
                repository_id=session.repository_id,
                provider=provider,
                deployment_intent=session.current_intent or {},
            )
            await chat_service.set_active_deployment(
                session_id=session_id,
                deployment_id=deployment_record.id,
                user_id=user_uuid,
            )

            deploy_from_chat_task.delay(
                session_id=str(session_id),
                user_id=str(user_uuid),
                repository_url=repo_full_name,
                branch=default_branch,
                provider=provider,
                provider_credentials=encrypted_credentials,
                intent_json=json.dumps(session.current_intent) if session.current_intent else "{}",
                target_repository=target_repository or repo_full_name,
                terraform_files_json=terraform_files_json,
                deployment_id=str(deployment_record.id),
            )
        except ChatDeploymentOrchestrationError as exc:
            with contextlib.suppress(Exception):
                await chat_service.clear_plan_approval(session_id, user_uuid)
            with contextlib.suppress(Exception):
                await chat_service.set_active_deployment(
                    session_id=session_id,
                    deployment_id=None,
                    user_id=user_uuid,
                )
            if deployment_record is not None:
                with contextlib.suppress(Exception):
                    await deployment_service.update_deployment_status(
                        deployment_record.id,
                        DeploymentStatus.FAILED,
                        error_message=exc.message,
                    )
            raise
        except Exception as exc:
            with contextlib.suppress(Exception):
                await chat_service.clear_plan_approval(session_id, user_uuid)
            with contextlib.suppress(Exception):
                await chat_service.set_active_deployment(
                    session_id=session_id,
                    deployment_id=None,
                    user_id=user_uuid,
                )
            if deployment_record is not None:
                with contextlib.suppress(Exception):
                    await deployment_service.update_deployment_status(
                        deployment_record.id,
                        DeploymentStatus.FAILED,
                        error_message=f"Failed to queue deployment: {SecretScrubber.scrub(str(exc))}",
                    )
            logger.exception(
                "Failed to queue deployment from chat session",
                extra={
                    "session_id": str(session_id),
                    "user_id": str(user_uuid),
                    "provider": provider,
                    "status": "failed_to_queue",
                },
            )
            raise ChatDeploymentOrchestrationError(
                "service_unavailable",
                "Deployment service temporarily unavailable. Please try again.",
            ) from exc

        phase_message = (
            "Creating pull request with infrastructure..."
            if has_terraform
            else "Generating infrastructure configuration..."
        )
        with contextlib.suppress(Exception):
            await chat_websocket_manager.publish_deployment_phase(
                str(session_id),
                "generating",
                phase_message,
            )

        logger.info(
            "Queued deployment PR creation from session",
            extra={
                "session_id": str(session_id),
                "deployment_id": str(deployment_record.id),
                "user_id": str(user_uuid),
                "provider": provider,
                "status": "queued",
            },
        )

        return DeploymentCreatePRResult(
            session_id=session_id,
            deployment_id=deployment_record.id,
            status="generating",
            message="Deployment started. A pull request will be created for review.",
        )

    async def _resolve_provider_credentials(
        self,
        session_id: UUID,
        user_uuid: UUID,
        provider: str,
        request_credentials: dict[str, str] | None,
    ) -> dict[str, str]:
        """Resolve provider credentials from saved settings or request body."""
        try:
            provider_type = ProviderType(provider)
        except ValueError as exc:
            raise ChatDeploymentOrchestrationError(
                "bad_request",
                f"Unsupported provider in plan: {provider}",
            ) from exc

        saved_creds = await provider_service.get_decrypted_credentials(user_uuid, provider_type)
        if saved_creds:
            logger.info(
                "Using saved provider credentials",
                extra={"session_id": str(session_id), "provider": provider},
            )
            return saved_creds

        if request_credentials:
            logger.info(
                "Using request-scoped provider credentials",
                extra={"session_id": str(session_id), "provider": provider},
            )
            return request_credentials

        required_fields = ["do_token"] if provider == ProviderType.DIGITALOCEAN.value else ["api_token"]
        await chat_websocket_manager.publish_credential_request(
            str(session_id),
            provider,
            required_fields,
        )
        raise ChatDeploymentOrchestrationError(
            "bad_request",
            f"No {provider} credentials available. Add credentials in Settings > Providers.",
        )

    async def _get_repository_access_token(
        self,
        user_id: UUID,
        repository_id: UUID,
        target_repository: str | None = None,
    ) -> tuple[str, str, str]:
        """Get GitHub App access token context for a repository."""
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                SELECT r.github_full_name, r.default_branch
                FROM repositories r
                WHERE r.id = $1 AND r.user_id = $2
                """,
                repository_id,
                user_id,
            )

        if not row:
            raise ChatDeploymentOrchestrationError("not_found", "Repository not found")

        repo_full_name = row["github_full_name"]
        target_repo = target_repository or repo_full_name

        installation = await github_service.get_installation_for_repo(target_repo)
        if not installation:
            raise ChatDeploymentOrchestrationError(
                "forbidden",
                f"GitHub App is not installed for repository {target_repo}.",
            )

        permissions = installation.get("permissions", {}) if isinstance(installation, dict) else {}
        missing_permissions: list[str] = []
        if not _has_write_permission(permissions.get("contents")):
            missing_permissions.append("contents:write")
        if not _has_write_permission(permissions.get("pull_requests")):
            missing_permissions.append("pull_requests:write")
        if missing_permissions:
            raise ChatDeploymentOrchestrationError(
                "forbidden",
                "GitHub App installation is missing required repository permissions: "
                f"{', '.join(missing_permissions)}. "
                "Update app permissions and reinstall/refresh the app on this repository.",
            )

        access_token = await github_service.get_installation_access_token(installation["id"])
        return access_token, row["github_full_name"], row["default_branch"]


chat_deployment_orchestration_service = ChatDeploymentOrchestrationService()
