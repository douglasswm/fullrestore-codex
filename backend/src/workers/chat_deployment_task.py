"""Chat-specific deployment task using GitOps workflow.

This task wraps the main deploy_task for chat-initiated deployments,
providing chat-specific WebSocket updates throughout the deployment process.
"""

import asyncio
import logging
import threading
from collections.abc import Awaitable
from typing import Any
from uuid import UUID

import httpx
from celery import shared_task

from src.models.chat import MessageRole
from src.services.chat_service import chat_service
from src.services.chat_websocket import chat_websocket_manager
from src.services.error_analyzer import analyze_error
from src.services.github_service import github_service
from src.workers import BaseTask
from src.workers.deployment_worker import deploy_task

logger = logging.getLogger(__name__)

# Thread-local storage for event loop reuse
_thread_local = threading.local()


def run_async[T](coro: Awaitable[T]) -> T:
    """Run an async coroutine, reusing the event loop within a thread.

    Reuses the same event loop for all calls in the same thread to avoid
    issues with asyncpg connection pools being bound to specific event loops.
    """
    loop = getattr(_thread_local, "loop", None)
    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _thread_local.loop = loop

    return loop.run_until_complete(coro)


class NonRetryableDeploymentError(Exception):
    """Deployment failure that should not be retried by Celery autoretry."""


def _has_write_permission(permission: str | None) -> bool:
    """Check whether a GitHub App permission level allows writes."""
    return permission in {"write", "admin"}


@shared_task(
    bind=True,
    base=BaseTask,
    name="deploy_from_chat",
    dont_autoretry_for=(NonRetryableDeploymentError,),
)
def deploy_from_chat_task(
    self: BaseTask,
    session_id: str,
    user_id: str,
    repository_url: str,
    branch: str,
    provider: str,
    provider_credentials: str,  # Encrypted credentials string
    intent_json: str,
    target_repository: str | None = None,
    terraform_files_json: str | None = None,  # Context Lake v2: Pre-generated Terraform
    deployment_id: str | None = None,  # Pre-created deployment record ID
) -> dict[str, Any]:
    """Deploy infrastructure from chat session using GitOps workflow.

    Context Lake v2 optimized flow:
    - If terraform_files_json is provided: Skip regeneration, create PR directly
    - If not provided: Fall back to legacy flow (generate via deploy_task)

    This task:
    1. Creates a deployment record
    2. Creates PR with Terraform files (pre-generated or via deploy_task)
    3. Publishes chat-specific WebSocket updates

    Args:
        self: Celery task instance
        session_id: Chat session ID
        user_id: User ID
        repository_url: GitHub repository URL (owner/repo)
        branch: Branch to deploy
        provider: Target cloud provider
        provider_credentials: Encrypted credentials string
        intent_json: DeploymentIntent as JSON string (legacy)
        target_repository: GitOps target repo for Terraform files
        terraform_files_json: Pre-generated Terraform files as JSON (Context Lake v2)

    Returns:
        Dict with deployment_id, status, and PR details
    """
    import json as json_module

    from src.services.gitops_service import gitops_service

    has_pregenerated = terraform_files_json is not None

    logger.info(
        "Starting GitOps deployment from chat",
        extra={
            "session_id": session_id,
            "user_id": user_id,
            "repository_url": repository_url,
            "has_pregenerated_terraform": has_pregenerated,
        },
    )

    current_deployment_id = deployment_id or self.request.id
    pr_target_repo = target_repository or repository_url

    # Phase message depends on whether we have pre-generated files
    if has_pregenerated:
        phase_message = "Creating pull request with infrastructure..."
    else:
        phase_message = "Generating Terraform configuration with Context Lake..."

    run_async(
        chat_websocket_manager.publish_deployment_phase(
            session_id,
            "generating",
            phase_message,
        )
    )

    try:
        # Get GitHub access token for the repository
        installation = run_async(github_service.get_installation_for_repo(pr_target_repo))
        if not installation:
            raise NonRetryableDeploymentError(
                f"GitHub App is not installed for repository {pr_target_repo}. Install the app and retry."
            )

        permissions = installation.get("permissions", {}) if isinstance(installation, dict) else {}
        missing_permissions: list[str] = []
        if not _has_write_permission(permissions.get("contents")):
            missing_permissions.append("contents:write")
        if not _has_write_permission(permissions.get("pull_requests")):
            missing_permissions.append("pull_requests:write")
        if missing_permissions:
            raise NonRetryableDeploymentError(
                "GitHub App installation is missing required repository permissions: "
                f"{', '.join(missing_permissions)}. "
                "Update app permissions and reinstall/refresh the app on this repository."
            )

        access_token = run_async(github_service.get_installation_access_token(installation["id"]))

        if has_pregenerated:
            # Context Lake v2: Use pre-generated Terraform files (skip regeneration)
            terraform_files = json_module.loads(terraform_files_json)

            # Validate structure before using
            if not isinstance(terraform_files, dict) or not terraform_files:
                raise ValueError(
                    f"Invalid terraform_files structure: expected non-empty dict, got {type(terraform_files).__name__}"
                )

            logger.info(
                "Using pre-generated Terraform files",
                extra={
                    "session_id": session_id,
                    "file_count": len(terraform_files),
                    "files": list(terraform_files),
                },
            )

            # Create PR directly with pre-generated files
            gitops_result = run_async(
                gitops_service.create_deployment_pr(
                    deployment_id=current_deployment_id,
                    repo_full_name=pr_target_repo,
                    terraform_files=terraform_files,
                    deployment_name=f"{repository_url} to {provider}",
                    access_token=access_token,
                    base_branch=branch,
                )
            )

            # Update deployment record with GitOps PR details
            from src.models.deployment import DeploymentStatus
            from src.services.deployment_service import deployment_service

            run_async(
                deployment_service.update_gitops_fields(
                    deployment_id=current_deployment_id,
                    use_gitops=True,
                    gitops_branch=gitops_result.branch_name,
                    pull_request_number=gitops_result.pull_request_number,
                    pull_request_url=gitops_result.pull_request_url,
                    pull_request_status="open",
                )
            )
            run_async(
                deployment_service.update_deployment_status(
                    deployment_id=current_deployment_id,
                    status=DeploymentStatus.PENDING_REVIEW,
                )
            )

            result = {
                "deployment_id": current_deployment_id,
                "status": "pending_review",
                "pull_request_url": gitops_result.pull_request_url,
                "pull_request_number": gitops_result.pull_request_number,
                "branch": gitops_result.branch_name,
            }

        else:
            # Legacy flow: Call deploy_task which generates Terraform via Context Lake
            result = deploy_task.apply(
                kwargs={
                    "user_id": user_id,
                    "repository_url": repository_url,
                    "access_token": access_token,
                    "provider": provider,
                    "provider_credentials": provider_credentials,
                    "branch": branch,
                    "target_repo": pr_target_repo,
                    "deployment_id": current_deployment_id,
                }
            ).get(timeout=600)  # 10 minute timeout

        # Notify chat of PR creation and persist as message with component
        if result.get("pull_request_url"):
            run_async(
                chat_websocket_manager.publish_deployment_phase(
                    session_id,
                    "pending_review",
                    "Pull request created! Review and merge to deploy.",
                )
            )
            run_async(
                chat_websocket_manager.publish_pr_created(
                    session_id,
                    result["pull_request_url"],
                    result["pull_request_number"],
                )
            )

            # Create chat message with pr_created component (persists in history)
            pr_created_component = {
                "type": "pr_created",
                "pr_url": result["pull_request_url"],
                "pr_number": result["pull_request_number"],
                "repository": pr_target_repo,
                "branch": result.get("branch", "fullrestore-deployment"),
                "status": "pending_review",
                "title": f"Deploy {repository_url} infrastructure",
                "description": "Review the Terraform changes and merge to apply.",
            }
            run_async(
                chat_service.add_message(
                    session_id=UUID(session_id),
                    role=MessageRole.ASSISTANT,
                    content="Pull request created! Review and merge to deploy your infrastructure.",
                    components=[pr_created_component],
                )
            )

        # Update chat session with deployment info
        run_async(
            chat_service.set_active_deployment(
                session_id=UUID(session_id),
                deployment_id=UUID(result["deployment_id"]),
                user_id=UUID(user_id),
            )
        )

        logger.info(
            "GitOps deployment PR created from chat",
            extra={
                "session_id": session_id,
                "deployment_id": result["deployment_id"],
                "pr_url": result.get("pull_request_url"),
                "pregenerated": has_pregenerated,
            },
        )

        return {
            "success": True,
            "session_id": session_id,
            "deployment_id": result["deployment_id"],
            "pull_request_url": result.get("pull_request_url"),
            "pull_request_number": result.get("pull_request_number"),
            "status": "pending_review",
        }

    except Exception as e:
        original_error = e
        if isinstance(e, httpx.HTTPStatusError) and e.response is not None:
            if e.response.status_code in {401, 403}:
                e = NonRetryableDeploymentError(
                    "GitHub denied write access to the repository. Ensure the GitHub App installation has "
                    "'Contents: Read and write' and 'Pull requests: Read and write' permissions, then retry."
                )
            elif e.response.status_code == 404:
                e = NonRetryableDeploymentError(
                    f"Repository {pr_target_repo} was not found or is not accessible to the GitHub App installation."
                )

        should_finalize_failure = isinstance(e, NonRetryableDeploymentError) or self.request.retries >= self.max_retries
        logger.error(
            "Chat deployment failed",
            extra={
                "session_id": session_id,
                "deployment_id": current_deployment_id,
                "error": str(e),
                "non_retryable": isinstance(e, NonRetryableDeploymentError),
            },
        )

        # Persist terminal failures and unlock chat session for retries.
        if should_finalize_failure:
            from src.models.deployment import DeploymentStatus
            from src.services.deployment_service import deployment_service

            try:
                run_async(
                    deployment_service.update_deployment_status(
                        deployment_id=current_deployment_id,
                        status=DeploymentStatus.FAILED,
                        error_message=str(e),
                    )
                )
            except Exception:
                logger.exception(
                    "Failed to persist failed deployment status",
                    extra={"session_id": session_id, "deployment_id": current_deployment_id},
                )

            try:
                run_async(
                    chat_service.clear_plan_approval(
                        session_id=UUID(session_id),
                        user_id=UUID(user_id),
                    )
                )
                run_async(
                    chat_service.set_active_deployment(
                        session_id=UUID(session_id),
                        deployment_id=None,
                        user_id=UUID(user_id),
                    )
                )
            except Exception:
                logger.exception(
                    "Failed to clear session approval lock after terminal deployment error",
                    extra={"session_id": session_id, "deployment_id": current_deployment_id},
                )

        # Publish error with recovery suggestions
        error_str = str(e)
        recovery = analyze_error(error_str)

        if recovery:
            run_async(
                chat_websocket_manager._publish(
                    session_id,
                    "deployment_error",
                    {
                        "error": error_str,
                        "recovery": {
                            "error_type": recovery.error_type,
                            "message": recovery.message,
                            "suggestions": recovery.suggestions,
                            "actions": recovery.actions,
                        },
                    },
                )
            )
        else:
            run_async(
                chat_websocket_manager.publish_deployment_failed(
                    session_id=session_id,
                    deployment_id="",
                    error=error_str,
                )
            )

        if isinstance(e, NonRetryableDeploymentError):
            raise e
        if original_error is e:
            raise
        raise original_error from e
