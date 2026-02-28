"""
Deployment worker for async deployment execution.
T068 [US1] - Celery task for background deployment.
T148 [US4] - Extended for webhook-triggered redeploy logic.
T200 [GitOps] - Updated to use GitOps PR-based workflow.
"""

import asyncio
import logging
import re
import threading
from collections.abc import Awaitable
from typing import Any, TypeVar

from celery import shared_task

from src.models.cloud_provider import CloudProvider
from src.models.deployment import DeploymentStatus
from src.models.provider import ProviderType
from src.services.deployment_service import deployment_service
from src.services.execution_service import execution_service
from src.services.gitops_service import gitops_service
from src.services.log_service import log_service
from src.utils.credential_encryption import decrypt_credentials
from src.workers import BaseTask

logger = logging.getLogger(__name__)
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")

T = TypeVar("T")


# Thread-local storage for event loop reuse
_thread_local = threading.local()


def run_async[T](coro: Awaitable[T]) -> T:
    """Run an async coroutine, reusing the event loop within a thread.

    Reuses the same event loop for all calls in the same thread to avoid
    issues with asyncpg connection pools being bound to specific event loops.

    Args:
        coro: Async coroutine to execute

    Returns:
        Result from the coroutine
    """
    # Get or create an event loop for this thread
    loop = getattr(_thread_local, "loop", None)
    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _thread_local.loop = loop

    return loop.run_until_complete(coro)


class TriggerType:
    """Deployment trigger types for tracking (FR-037)."""

    MANUAL = "manual"
    PUSH = "push"  # Automatic on git push
    WEBHOOK = "webhook"  # Generic webhook trigger
    ROLLBACK = "rollback"


def _normalize_provider_type(raw_provider: str | ProviderType) -> ProviderType:
    """Normalize persisted provider string values to ProviderType enum."""
    if isinstance(raw_provider, ProviderType):
        return raw_provider
    return ProviderType(str(raw_provider))


def _sanitize_cli_output(value: str | None, max_len: int | None = None) -> str:
    """Strip ANSI escape codes and optionally truncate output."""
    text = value or ""
    clean = _ANSI_ESCAPE_RE.sub("", text)
    if max_len is not None:
        return clean[:max_len]
    return clean


@shared_task(bind=True, base=BaseTask, name="deploy")
def deploy_task(
    self: BaseTask,
    user_id: str,
    repository_url: str,
    access_token: str,
    provider: str,
    provider_credentials: str,  # Encrypted credentials string
    branch: str = "main",
    env_values: dict[str, str] | None = None,
    user_preferences: str | None = None,
    # Multi-service deployment parameters
    service_name: str | None = None,
    source_dir: str | None = None,
    dockerfile_path: str | None = None,
    build_command: str | None = None,
    start_command: str | None = None,
    exposed_port: int | None = None,
    deployment_mode: str | None = None,
    target_repo: str | None = None,  # GitOps: target repo for Terraform files
    deployment_id: str | None = None,  # Pre-created deployment record ID
) -> dict[str, Any]:
    """Deploy a repository using GitOps workflow.

    All deployments now go through the GitOps PR-based approval flow:
    1. Generate configuration (analyze, synthesize Terraform, security scan)
    2. Create a PR with the generated Terraform files
    3. User reviews and approves the PR
    4. Webhook triggers Terraform apply on PR merge

    Args:
        self: Celery task instance
        user_id: User ID
        repository_url: GitHub repository URL (owner/repo)
        access_token: GitHub access token
        provider: Target cloud provider
        provider_credentials: Encrypted credentials string
        branch: Branch to deploy
        env_values: Environment variable values
        user_preferences: Natural language infrastructure preferences
        service_name: Name of the service being deployed (for multi-service repos)
        source_dir: Source directory relative to repo root
        dockerfile_path: Path to Dockerfile if using Docker
        build_command: Custom build command
        start_command: Custom start command
        exposed_port: Port the service exposes
        deployment_mode: How to deploy: buildpack, dockerfile, or compose
        target_repo: Target repository for Terraform files (defaults to source repo)
        deployment_id: Pre-created deployment record ID (created by API endpoint)

    Returns:
        Dict with deployment_id, status, and PR details
    """
    # Decrypt credentials at the start
    credentials = decrypt_credentials(provider_credentials)

    logger.info(
        "Starting GitOps deployment",
        extra={
            "user_id": user_id,
            "repository": repository_url,
            "provider": provider,
            "branch": branch,
        },
    )

    # Use provided deployment_id if available, fall back to Celery task ID for backward compat
    task_id = deployment_id or self.request.id

    try:
        # Step 1: Generate Configuration (analysis, synthesis, security scan)
        run_async(
            log_service.log(
                deployment_id=task_id,
                message="Starting GitOps deployment workflow...",
                log_type="system",
            )
        )

        intent, terraform_files, _image_uri = run_async(
            execution_service.generate_configuration(
                user_id=user_id,
                repository_url=repository_url,
                access_token=access_token,
                provider=CloudProvider(provider),
                provider_credentials=credentials,
                branch=branch,
                env_values=env_values,
                deployment_id=task_id,
                user_preferences=user_preferences,
                # Multi-service parameters
                service_name=service_name,
                source_dir=source_dir,
                dockerfile_path=dockerfile_path,
                build_command=build_command,
                start_command=start_command,
                exposed_port=exposed_port,
                deployment_mode=deployment_mode,
            )
        )

        # Step 2: Create PR with Terraform files
        run_async(
            log_service.log(
                deployment_id=task_id,
                message="Creating Pull Request for deployment review...",
                log_type="system",
            )
        )

        # Use target_repo if provided, otherwise use source repo
        pr_target_repo = target_repo or repository_url

        gitops_result = run_async(
            gitops_service.create_deployment_pr(
                deployment_id=task_id,
                repo_full_name=pr_target_repo,
                terraform_files=terraform_files,
                deployment_name=f"{repository_url} to {provider}",
                access_token=access_token,
                base_branch=branch,
            )
        )

        # Step 3: Run security scans (non-blocking, post to PR comment)
        security_result = None
        try:
            security_result = run_async(
                execution_service.run_security_scans_for_pr(
                    deployment_id=task_id,
                    terraform_files=terraform_files,
                    deployment_intent=intent.model_dump(),
                )
            )
        except Exception as scan_error:
            logger.warning(f"Security scan failed for {task_id}: {scan_error}")

        # Store security scan results in database
        from src.models.deployment import SecurityScanStatus

        if security_result is not None:
            # Determine scan status
            if security_result.passed:
                scan_status = SecurityScanStatus.PASSED.value
            elif security_result.blocking_failures:
                scan_status = SecurityScanStatus.ERROR.value
            else:
                scan_status = SecurityScanStatus.WARNING.value

            # Count issues
            issues_count = 0
            if security_result.checkov_result and security_result.checkov_result.failed_checks:
                issues_count += len(security_result.checkov_result.failed_checks)
            if security_result.opa_result and security_result.opa_result.violations:
                issues_count += len(security_result.opa_result.violations)

            run_async(
                deployment_service.update_security_scan(
                    deployment_id=task_id,
                    security_scan_status=scan_status,
                    security_issues_count=issues_count,
                )
            )
        else:
            # Security scan unavailable
            run_async(
                deployment_service.update_security_scan(
                    deployment_id=task_id,
                    security_scan_status=SecurityScanStatus.UNAVAILABLE.value,
                    security_issues_count=None,
                )
            )

        # Post security results as PR comment (with retry for transient failures)
        if security_result is not None:
            import time

            import httpx

            max_retries = 2
            for attempt in range(max_retries + 1):
                try:
                    run_async(
                        gitops_service.post_security_scan_result(
                            repo_full_name=pr_target_repo,
                            pr_number=gitops_result.pull_request_number,
                            deployment_id=task_id,
                            security_result=security_result,
                            access_token=access_token,
                        )
                    )
                    break  # Success
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 403 and "rate limit" in str(e).lower():
                        # Rate limited - wait and retry
                        if attempt < max_retries:
                            logger.warning(f"GitHub rate limited, retrying in 60s (attempt {attempt + 1})")
                            time.sleep(60)
                        else:
                            logger.error(f"Failed to post security comment after {max_retries} retries")
                    elif e.response.status_code in (401, 403):
                        # Auth error - don't retry, log and continue
                        logger.error(f"Auth error posting security comment: {e}")
                        break
                    else:
                        raise
                except Exception as comment_error:
                    logger.warning(f"Failed to post security comment: {comment_error}")
                    break

        try:
            # Step 4: Update deployment status to pending_review
            run_async(
                deployment_service.update_gitops_fields(
                    deployment_id=task_id,
                    use_gitops=True,
                    gitops_branch=gitops_result.branch_name,
                    pull_request_number=gitops_result.pull_request_number,
                    pull_request_url=gitops_result.pull_request_url,
                    pull_request_status="open",
                )
            )

            run_async(
                deployment_service.update_deployment_status(
                    deployment_id=task_id,
                    status=DeploymentStatus.PENDING_REVIEW,
                    deployment_intent=intent.model_dump(),
                )
            )

            run_async(
                log_service.log(
                    deployment_id=task_id,
                    message=f"Pull Request created: {gitops_result.pull_request_url}",
                    log_type="system",
                )
            )

            run_async(
                log_service.log(
                    deployment_id=task_id,
                    message="Awaiting PR approval. Review and merge to provision infrastructure.",
                    log_type="system",
                )
            )

            logger.info(
                "GitOps PR created",
                extra={
                    "deployment_id": task_id,
                    "pr_number": gitops_result.pull_request_number,
                    "pr_url": gitops_result.pull_request_url,
                    "status": "pending_review",
                },
            )

            return {
                "deployment_id": task_id,
                "status": "pending_review",
                "pull_request_url": gitops_result.pull_request_url,
                "pull_request_number": gitops_result.pull_request_number,
                "branch": gitops_result.branch_name,
            }

        except Exception as db_error:
            logger.error(
                f"Failed to update deployment status after PR creation: {db_error}",
                extra={"deployment_id": task_id, "pr_number": gitops_result.pull_request_number},
            )

            # Attempt rollback: Close the PR we just created
            try:
                run_async(
                    log_service.log(
                        deployment_id=task_id,
                        message="Error updating deployment. Rolling back (closing PR)...",
                        log_type="stderr",
                    )
                )
                run_async(
                    gitops_service.close_deployment_pr(
                        repo_full_name=pr_target_repo,
                        pull_number=gitops_result.pull_request_number,
                        access_token=access_token,
                    )
                )
            except Exception as rollback_error:
                logger.error(f"Failed to close orphan PR: {rollback_error}")

            raise db_error

    except Exception as e:
        logger.error(
            "GitOps deployment failed",
            extra={
                "repository": repository_url,
                "error": str(e),
            },
        )

        # Update deployment status to failed (if record exists)
        try:
            run_async(
                deployment_service.update_deployment_status(
                    deployment_id=task_id,
                    status=DeploymentStatus.FAILED,
                    error_message=str(e),
                )
            )
        except Exception as status_error:
            logger.warning(
                f"Could not update deployment status (record may not exist): {status_error}",
                extra={"deployment_id": task_id},
            )

        run_async(
            log_service.log(
                deployment_id=task_id,
                message=f"Deployment failed: {e!s}",
                log_type="stderr",
            )
        )

        raise


@shared_task(bind=True, base=BaseTask, name="destroy")
def destroy_task(
    self: BaseTask,
    deployment_id: str,
    user_id: str,
    terraform_files: dict[str, str],
    credentials: dict[str, str],
) -> dict[str, Any]:
    """Destroy deployed infrastructure asynchronously.

    T167 [US6] - Fixed to update deployment status in Redis.

    Args:
        self: Celery task instance
        deployment_id: Deployment ID
        user_id: User ID
        terraform_files: Terraform configuration files
        credentials: Provider credentials

    Returns:
        Destruction result as dict
    """
    from src.models.deployment import DeploymentStatus
    from src.models.notification import NotificationType
    from src.services.deployment_service import deployment_service
    from src.services.notification_service import notification_service

    logger.info(
        "Starting infrastructure teardown",
        extra={
            "deployment_id": deployment_id,
            "user_id": user_id,
        },
    )

    try:
        result = run_async(
            execution_service.destroy(
                deployment_id=deployment_id,
                user_id=user_id,
                terraform_files=terraform_files,
                credentials=credentials,
            )
        )

        # T167 BUG FIX: Update deployment status in Redis
        run_async(
            deployment_service.update_deployment_status(
                deployment_id,
                result.status,
                error_message=result.error_message if result.status == DeploymentStatus.FAILED else None,
            )
        )

        # Send notification based on result
        if result.status == DeploymentStatus.DESTROYED:
            run_async(
                notification_service.create_notification(
                    user_id=user_id,
                    notification_type=NotificationType.TEARDOWN_COMPLETED,
                    deployment_id=deployment_id,
                    message="Deployment infrastructure has been destroyed",
                )
            )
        elif result.status == DeploymentStatus.FAILED:
            run_async(
                notification_service.create_notification(
                    user_id=user_id,
                    notification_type=NotificationType.DEPLOYMENT_FAILED,
                    deployment_id=deployment_id,
                    message=f"Teardown failed: {result.error_message}",
                )
            )

        logger.info(
            "Teardown completed",
            extra={
                "deployment_id": deployment_id,
                "status": result.status.value,
            },
        )

        return result.model_dump(mode="json")

    except Exception as e:
        logger.error(
            "Teardown failed",
            extra={
                "deployment_id": deployment_id,
                "error": str(e),
            },
        )

        # Update status to FAILED on exception
        try:
            run_async(
                deployment_service.update_deployment_status(
                    deployment_id,
                    DeploymentStatus.FAILED,
                    error_message=f"Teardown failed: {e!s}",
                )
            )
        except Exception:
            logger.exception("Failed to update status after teardown failure")

        raise


@shared_task(bind=True, base=BaseTask, name="redeploy")
def redeploy_task(
    self: BaseTask,
    deployment_id: str,
    user_id: str,
    repository_url: str,
    access_token: str,
    provider: str,
    provider_credentials: str,  # Encrypted credentials string
    branch: str = "main",
    env_values: dict[str, str] | None = None,
    commit_sha: str | None = None,
    commit_message: str | None = None,
    triggered_by: str = TriggerType.MANUAL,
) -> dict[str, Any]:
    """Redeploy an existing deployment.

    Implements FR-037: Tracks commit SHA and message for deployments.

    Args:
        self: Celery task instance
        deployment_id: Existing deployment ID
        user_id: User ID
        repository_url: GitHub repository URL
        access_token: GitHub access token
        provider: Target cloud provider
        provider_credentials: Encrypted credentials string
        branch: Branch to deploy
        env_values: Environment variable values
        commit_sha: Git commit SHA that triggered the redeploy (FR-037)
        commit_message: Git commit message (FR-037)
        triggered_by: What triggered this deployment (manual, push, webhook)

    Returns:
        Deployment result as dict
    """
    logger.info(
        "Starting redeployment",
        extra={
            "deployment_id": deployment_id,
            "user_id": user_id,
            "repository": repository_url,
            "commit_sha": commit_sha[:7] if commit_sha else None,
            "triggered_by": triggered_by,
        },
    )

    # Reuse deploy logic
    result = deploy_task(
        user_id=user_id,
        repository_url=repository_url,
        access_token=access_token,
        provider=provider,
        provider_credentials=provider_credentials,
        branch=branch,
        env_values=env_values,
    )

    # Add commit tracking info to result (FR-037)
    if isinstance(result, dict):
        result["commit_sha"] = commit_sha
        result["commit_message"] = commit_message
        result["triggered_by"] = triggered_by
        result["previous_deployment_id"] = deployment_id

    return result


@shared_task(bind=True, base=BaseTask, name="webhook_redeploy")
def webhook_redeploy_task(
    self: BaseTask,
    deployment_id: str,
    user_id: str,
    repository_url: str,
    access_token: str,
    provider: str,
    provider_credentials: str,  # Encrypted credentials string
    branch: str,
    commit_sha: str,
    commit_message: str,
    env_values: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Redeploy triggered by GitHub webhook push event.

    Implements FR-036: Automatic redeployment on push to default branch.
    Implements FR-037: Tracks commit SHA and message for deployments.

    This task is specifically for webhook-triggered deployments,
    with full commit tracking and proper trigger type labeling.

    Args:
        self: Celery task instance
        deployment_id: Existing deployment ID to redeploy
        user_id: User ID
        repository_url: GitHub repository URL (owner/repo)
        access_token: GitHub access token (from installation)
        provider: Target cloud provider
        provider_credentials: Encrypted credentials string
        branch: Branch that was pushed to
        commit_sha: Git commit SHA that triggered the push
        commit_message: Git commit message
        env_values: Environment variable values

    Returns:
        Deployment result as dict with commit tracking info
    """
    # Decrypt credentials at the start
    credentials = decrypt_credentials(provider_credentials)

    logger.info(
        "Starting webhook-triggered redeployment",
        extra={
            "deployment_id": deployment_id,
            "user_id": user_id,
            "repository": repository_url,
            "branch": branch,
            "commit_sha": commit_sha[:7] if commit_sha else None,
            "commit_message": commit_message[:50] if commit_message else None,
        },
    )

    try:
        # Use Celery task ID as the new deployment ID
        task_id = self.request.id

        result = run_async(
            execution_service.deploy(
                user_id=user_id,
                repository_url=repository_url,
                access_token=access_token,
                provider=CloudProvider(provider),
                provider_credentials=credentials,
                branch=branch,
                env_values=env_values,
                deployment_id=task_id,
            )
        )

        # Build response with commit tracking (FR-037)
        response = result.model_dump(mode="json")
        response["commit_sha"] = commit_sha
        response["commit_message"] = commit_message
        response["triggered_by"] = TriggerType.PUSH
        response["previous_deployment_id"] = deployment_id

        logger.info(
            "Webhook-triggered deployment completed",
            extra={
                "deployment_id": response.get("deployment_id"),
                "status": response.get("status"),
                "live_url": response.get("live_url"),
                "commit_sha": commit_sha[:7] if commit_sha else None,
            },
        )

        return response

    except Exception as e:
        logger.error(
            "Webhook-triggered deployment failed",
            extra={
                "deployment_id": deployment_id,
                "repository": repository_url,
                "commit_sha": commit_sha[:7] if commit_sha else None,
                "error": str(e),
            },
        )
        raise


@shared_task(bind=True, base=BaseTask, name="rollback")
def rollback_task(
    self: BaseTask,
    deployment_id: str,
    target_version: int,
    user_id: str,
    repository_url: str,
    access_token: str,
    provider: str,
    provider_credentials: str,  # Encrypted credentials string
    previous_intent: dict[str, Any],
    branch: str = "main",
) -> dict[str, Any]:
    """Rollback a deployment to a previous version.

    T156 [US5] - Rollback functionality.

    Args:
        self: Celery task instance
        deployment_id: Deployment ID to rollback
        target_version: Version number to rollback to
        user_id: User ID
        repository_url: GitHub repository URL
        access_token: GitHub access token
        provider: Target cloud provider
        provider_credentials: Encrypted credentials string
        previous_intent: DeploymentIntent from history
        branch: Branch to deploy

    Returns:
        Rollback result as dict
    """
    from src.models.deployment import DeploymentStatus
    from src.services.deployment_service import deployment_service

    # Decrypt credentials at the start
    credentials = decrypt_credentials(provider_credentials)

    logger.info(
        "Starting rollback",
        extra={
            "deployment_id": deployment_id,
            "target_version": target_version,
            "user_id": user_id,
            "repository": repository_url,
        },
    )

    try:
        # Update status to ROLLING_BACK
        run_async(
            deployment_service.update_deployment_status(
                deployment_id,
                DeploymentStatus.ROLLING_BACK,
            )
        )

        # Execute deployment with the previous intent
        result = run_async(
            execution_service.deploy(
                user_id=user_id,
                repository_url=repository_url,
                access_token=access_token,
                provider=CloudProvider(provider),
                provider_credentials=credentials,
                branch=branch,
                deployment_id=deployment_id,
                deployment_intent=previous_intent,
            )
        )

        # Build response
        response = result.model_dump(mode="json")
        response["triggered_by"] = TriggerType.ROLLBACK
        response["rollback_target_version"] = target_version

        logger.info(
            "Rollback completed",
            extra={
                "deployment_id": deployment_id,
                "target_version": target_version,
                "status": response.get("status"),
                "live_url": response.get("live_url"),
            },
        )

        return response

    except Exception as e:
        logger.error(
            "Rollback failed",
            extra={
                "deployment_id": deployment_id,
                "target_version": target_version,
                "error": str(e),
            },
        )

        # Update status to FAILED on error
        try:
            run_async(
                deployment_service.update_deployment_status(
                    deployment_id,
                    DeploymentStatus.FAILED,
                    error_message=f"Rollback failed: {e!s}",
                )
            )
        except Exception:
            logger.exception("Failed to update status after rollback failure")

        raise


@shared_task(bind=True, base=BaseTask, name="plan_deployment")
def plan_deployment_task(
    self: BaseTask,
    deployment_id: str,
    pr_number: int,
    repo_full_name: str,
    installation_id: int,
    user_id: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    """Run terraform plan only, post result as PR comment.

    Triggered by: PR opened/synchronized webhook (Native GitOps).
    This replaces Atlantis for plan operations.

    Args:
        self: Celery task instance
        deployment_id: Deployment ID
        pr_number: Pull request number
        repo_full_name: Repository in format 'owner/repo'
        installation_id: GitHub App installation ID
        user_id: Optional deployment owner ID (avoids an extra DB lookup when provided)
        provider: Optional provider name (avoids an extra DB lookup when provided)

    Returns:
        Plan result with success status and output
    """
    import base64
    import re
    import time

    from src.metrics import GITOPS_TASK_DURATION, GITOPS_TASK_TOTAL
    from src.models.deployment import DeploymentStatus
    from src.sandbox.docker_runtime import docker_runtime
    from src.services.deployment_service import deployment_service
    from src.services.github_service import github_service
    from src.services.gitops_service import gitops_service
    from src.services.provider_service import provider_service
    from src.utils.terraform_normalizer import normalize_terraform_files

    start_time = time.time()

    logger.info(
        "Starting plan-only deployment",
        extra={
            "deployment_id": deployment_id,
            "pr_number": pr_number,
            "repo_full_name": repo_full_name,
            "installation_id": installation_id,
        },
    )

    try:
        # Get installation access token
        access_token = run_async(github_service.get_installation_access_token(installation_id))

        deployment_user_id = user_id
        deployment_provider = provider
        if not deployment_user_id or not deployment_provider:
            # Backward-compatible fallback for older callers.
            deployment = run_async(deployment_service.get_deployment(deployment_id))

            if not deployment:
                logger.error(f"Deployment {deployment_id} not found")
                return {
                    "success": False,
                    "error": "Deployment not found",
                    "deployment_id": deployment_id,
                }
            deployment_user_id = str(deployment.user_id)
            deployment_provider = str(deployment.provider)

        # Get terraform files from the PR branch in GitHub
        branch_name = f"fullrestore/deploy-{deployment_id[:8]}"
        terraform_path = f"terraform/fullrestore/{deployment_id}"
        terraform_files: dict[str, str] = {}

        # Fetch all terraform files: main.tf is required, others are optional
        required_files = ["main.tf"]
        optional_files = ["variables.tf", "outputs.tf", "provider.tf"]

        for tf_file in required_files + optional_files:
            try:
                file_response = run_async(
                    github_service.get_file_content_with_sha(
                        repo_full_name=repo_full_name,
                        file_path=f"{terraform_path}/{tf_file}",
                        branch=branch_name,
                        access_token=access_token,
                    )
                )
                content = base64.b64decode(file_response["content"]).decode("utf-8")
                terraform_files[tf_file] = content
            except Exception as e:
                if tf_file in required_files:
                    logger.error(f"Failed to fetch required file {tf_file}: {e}")
                    return {
                        "success": False,
                        "error": f"Could not fetch terraform files: {e}",
                        "deployment_id": deployment_id,
                    }
                else:
                    logger.info(f"Optional file {tf_file} not found, skipping: {e}")

        if not terraform_files:
            logger.error(f"No terraform files found for deployment {deployment_id}")
            return {
                "success": False,
                "error": "No terraform files found",
                "deployment_id": deployment_id,
            }
        terraform_files = normalize_terraform_files(terraform_files)

        # Get provider credentials from provider_credentials table
        provider_type = _normalize_provider_type(deployment_provider)
        credentials = run_async(
            provider_service.get_decrypted_credentials(
                user_id=deployment_user_id,
                provider=provider_type,
            )
        )

        if not credentials:
            logger.error(f"No credentials found for deployment {deployment_id}")
            return {
                "success": False,
                "error": "Provider credentials not found",
                "deployment_id": deployment_id,
            }

        # Update deployment status to PROVISIONING (used for planning)
        run_async(
            deployment_service.update_deployment_status(
                deployment_id,
                DeploymentStatus.PROVISIONING,
            )
        )

        # Run terraform plan in sandbox
        result = run_async(
            docker_runtime.execute(
                terraform_files=terraform_files,
                credentials=credentials,
                command="plan",
                auto_approve=False,
            )
        )

        # Parse plan output for resource counts
        plan_output = result.stdout or ""
        changes = {"add": 0, "change": 0, "destroy": 0}

        # Match patterns like "Plan: 2 to add, 1 to change, 0 to destroy"
        match = re.search(
            r"Plan:\s*(\d+)\s*to add,\s*(\d+)\s*to change,\s*(\d+)\s*to destroy",
            plan_output,
        )
        if match:
            changes["add"] = int(match.group(1))
            changes["change"] = int(match.group(2))
            changes["destroy"] = int(match.group(3))

        # Post plan result as PR comment
        run_async(
            gitops_service.post_plan_result(
                repo_full_name=repo_full_name,
                pr_number=pr_number,
                deployment_id=deployment_id,
                plan_output=plan_output,
                changes=changes,
                success=result.success,
                access_token=access_token,
                error_message=result.stderr if not result.success else None,
            )
        )

        # Update deployment status based on result
        if result.success:
            run_async(
                deployment_service.update_gitops_fields(
                    deployment_id=deployment_id,
                    last_plan_output=plan_output,
                    last_plan_status="success",
                )
            )
        else:
            run_async(
                deployment_service.update_gitops_fields(
                    deployment_id=deployment_id,
                    last_plan_output=plan_output,
                    last_plan_status="failure",
                )
            )
            # Set status back to pending on plan failure
            run_async(
                deployment_service.update_deployment_status(
                    deployment_id,
                    DeploymentStatus.PENDING,
                )
            )

        logger.info(
            f"Plan {'succeeded' if result.success else 'failed'} for deployment {deployment_id}",
            extra={
                "deployment_id": deployment_id,
                "pr_number": pr_number,
                "success": result.success,
                "changes": changes,
            },
        )

        # Record metrics
        status = "success" if result.success else "failure"
        GITOPS_TASK_TOTAL.labels(task_type="plan", status=status).inc()
        GITOPS_TASK_DURATION.labels(task_type="plan").observe(time.time() - start_time)

        return {
            "success": result.success,
            "deployment_id": deployment_id,
            "pr_number": pr_number,
            "plan_output": plan_output[:10000],  # Truncate for task result
            "changes": changes,
            "error": result.stderr if not result.success else None,
        }

    except Exception as e:
        logger.error(
            f"Plan failed for deployment {deployment_id}",
            extra={
                "deployment_id": deployment_id,
                "pr_number": pr_number,
                "error": str(e),
                "retry_count": self.request.retries,
                "max_retries": self.max_retries,
            },
        )

        is_final_attempt = self.request.retries >= self.max_retries

        # Post error comment only on terminal failure to avoid PR spam during retries.
        if is_final_attempt:
            try:
                access_token = run_async(github_service.get_installation_access_token(installation_id))
                run_async(
                    gitops_service.post_plan_result(
                        repo_full_name=repo_full_name,
                        pr_number=pr_number,
                        deployment_id=deployment_id,
                        plan_output="",
                        changes={"add": 0, "change": 0, "destroy": 0},
                        success=False,
                        access_token=access_token,
                        error_message=str(e),
                    )
                )
            except Exception as comment_error:
                logger.error(f"Failed to post error comment: {comment_error}")
        else:
            logger.info(
                "Skipping PR error comment for retryable plan failure",
                extra={
                    "deployment_id": deployment_id,
                    "pr_number": pr_number,
                    "retry_count": self.request.retries,
                },
            )

        # Record failure metrics
        GITOPS_TASK_TOTAL.labels(task_type="plan", status="failure").inc()
        GITOPS_TASK_DURATION.labels(task_type="plan").observe(time.time() - start_time)

        raise


@shared_task(bind=True, base=BaseTask, name="apply_deployment")
def apply_deployment_task(
    self: BaseTask,
    deployment_id: str,
    pr_number: int,
    repo_full_name: str,
    installation_id: int,
    user_id: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    """Run terraform apply after PR approval/merge.

    Triggered by: PR merged webhook or 'fullrestore apply' comment (Native GitOps).
    This replaces Atlantis for apply operations.

    Args:
        self: Celery task instance
        deployment_id: Deployment ID
        pr_number: Pull request number
        repo_full_name: Repository in format 'owner/repo'
        installation_id: GitHub App installation ID
        user_id: Optional deployment owner ID (avoids an extra DB lookup when provided)
        provider: Optional provider name (avoids an extra DB lookup when provided)

    Returns:
        Apply result with success status and live URL
    """
    import base64
    import time

    from src.metrics import GITOPS_TASK_DURATION, GITOPS_TASK_TOTAL
    from src.models.deployment import DeploymentStatus
    from src.sandbox.docker_runtime import docker_runtime
    from src.services.deployment_service import deployment_service
    from src.services.github_service import github_service
    from src.services.provider_service import provider_service
    from src.utils.terraform_normalizer import normalize_terraform_files

    start_time = time.time()

    logger.info(
        "Starting apply for deployment",
        extra={
            "deployment_id": deployment_id,
            "pr_number": pr_number,
            "repo_full_name": repo_full_name,
            "installation_id": installation_id,
        },
    )

    try:
        def _post_apply_error_feedback(error_message: str) -> None:
            """Post apply failure comment and persist failure status."""
            clean_error = _sanitize_cli_output(error_message, 5000)
            comment_body = f"""## ❌ Apply Failed

**Deployment:** `{deployment_id}`

### Error

```
{clean_error}
```

---
*Fix the errors and comment `fullrestore apply` to retry, or merge the PR and let webhook apply run.*
"""
            try:
                run_async(
                    github_service.create_issue_comment(
                        repo_full_name=repo_full_name,
                        issue_number=pr_number,
                        body=comment_body,
                        access_token=access_token,
                    )
                )
            except Exception as comment_error:
                logger.warning(f"Failed to post apply error comment: {comment_error}")

            try:
                run_async(
                    deployment_service.update_deployment_status(
                        deployment_id,
                        DeploymentStatus.FAILED,
                        error_message=_sanitize_cli_output(error_message, 500),
                    )
                )
            except Exception as status_error:
                logger.warning(f"Failed to persist apply error status: {status_error}")

        # Get installation access token
        access_token = run_async(github_service.get_installation_access_token(installation_id))

        deployment_user_id = user_id
        deployment_provider = provider
        if not deployment_user_id or not deployment_provider:
            # Backward-compatible fallback for callers that only pass deployment_id.
            deployment = run_async(deployment_service.get_deployment(deployment_id))

            if not deployment:
                logger.error(f"Deployment {deployment_id} not found")
                return {
                    "success": False,
                    "error": "Deployment not found",
                    "deployment_id": deployment_id,
                }
            deployment_user_id = str(deployment.user_id)
            deployment_provider = str(deployment.provider)

        # Get terraform files from GitHub.
        # Prefer main for merged-PR workflow, but fall back to deployment branch
        # for explicit `fullrestore apply` comments before merge.
        branch_candidates = ["main", f"fullrestore/deploy-{deployment_id[:8]}"]
        terraform_path = f"terraform/fullrestore/{deployment_id}"
        terraform_files: dict[str, str] = {}
        selected_branch: str | None = None
        last_required_error: Exception | None = None

        # Fetch all terraform files: main.tf is required, others are optional
        required_files = ["main.tf"]
        optional_files = ["variables.tf", "outputs.tf", "provider.tf"]

        for branch_name in branch_candidates:
            branch_files: dict[str, str] = {}
            missing_required = False

            for tf_file in required_files + optional_files:
                try:
                    file_response = run_async(
                        github_service.get_file_content_with_sha(
                            repo_full_name=repo_full_name,
                            file_path=f"{terraform_path}/{tf_file}",
                            branch=branch_name,
                            access_token=access_token,
                        )
                    )
                    content = base64.b64decode(file_response["content"]).decode("utf-8")
                    branch_files[tf_file] = content
                except Exception as e:
                    if tf_file in required_files:
                        missing_required = True
                        last_required_error = e
                        logger.info(f"Required file {tf_file} not found on branch {branch_name}: {e}")
                        break
                    else:
                        logger.info(f"Optional file {tf_file} not found on branch {branch_name}, skipping: {e}")

            if missing_required:
                continue

            if branch_files:
                terraform_files = branch_files
                selected_branch = branch_name
                break

        if not terraform_files:
            error_message = (
                "No terraform files found for apply. "
                f"Tried branches: {', '.join(branch_candidates)}. "
                f"Last error: {last_required_error!s}"
            )
            logger.error(error_message)
            _post_apply_error_feedback(error_message)
            return {
                "success": False,
                "error": error_message,
                "deployment_id": deployment_id,
            }
        terraform_files = normalize_terraform_files(terraform_files)

        logger.info(
            "Loaded terraform files for apply",
            extra={
                "deployment_id": deployment_id,
                "selected_branch": selected_branch,
                "file_count": len(terraform_files),
            },
        )

        # Get provider credentials
        provider_type = _normalize_provider_type(deployment_provider)
        credentials = run_async(
            provider_service.get_decrypted_credentials(
                user_id=deployment_user_id,
                provider=provider_type,
            )
        )

        if not credentials:
            error_message = "Provider credentials not found"
            logger.error(f"No credentials found for deployment {deployment_id}")
            _post_apply_error_feedback(error_message)
            return {
                "success": False,
                "error": error_message,
                "deployment_id": deployment_id,
            }

        # Update deployment status to DEPLOYING
        run_async(
            deployment_service.update_deployment_status(
                deployment_id,
                DeploymentStatus.DEPLOYING,
            )
        )

        # Run terraform apply in sandbox
        result = run_async(
            docker_runtime.execute(
                terraform_files=terraform_files,
                credentials=credentials,
                command="apply",
                auto_approve=True,
            )
        )

        # Extract live URL from outputs
        live_url = result.outputs.get("live_url") or result.outputs.get("url")
        clean_stderr = _sanitize_cli_output(result.stderr, 5000)
        clean_stdout = _sanitize_cli_output(result.stdout, 10000)

        # Post result as PR comment
        if result.success:
            comment_body = f"""## ✅ Apply Succeeded

**Deployment:** `{deployment_id}`

{f"**Live URL:** [{live_url}]({live_url})" if live_url else ""}

<details>
<summary>Show Apply Output</summary>

```
{clean_stdout if clean_stdout else "No output"}
```

</details>

---
*Applied by [FullRestore](https://fullrestore.dev) Native GitOps*
"""
        else:
            comment_body = f"""## ❌ Apply Failed

**Deployment:** `{deployment_id}`

### Error

```
{clean_stderr if clean_stderr else "Unknown error"}
```

<details>
<summary>Show Full Output</summary>

```
{clean_stdout if clean_stdout else "No output"}
```

</details>

---
*Fix the errors and create a new commit, or comment `fullrestore plan` to re-run*
"""

        run_async(
            github_service.create_issue_comment(
                repo_full_name=repo_full_name,
                issue_number=pr_number,
                body=comment_body,
                access_token=access_token,
            )
        )

        # Update deployment status
        if result.success:
            run_async(
                deployment_service.update_deployment_status(
                    deployment_id,
                    DeploymentStatus.LIVE,
                    live_url=live_url,
                )
            )
        else:
            run_async(
                    deployment_service.update_deployment_status(
                        deployment_id,
                        DeploymentStatus.FAILED,
                        error_message=_sanitize_cli_output(result.stderr, 500) if result.stderr else "Apply failed",
                    )
                )

        logger.info(
            f"Apply {'succeeded' if result.success else 'failed'} for deployment {deployment_id}",
            extra={
                "deployment_id": deployment_id,
                "pr_number": pr_number,
                "success": result.success,
                "live_url": live_url,
            },
        )

        # Record metrics
        status = "success" if result.success else "failure"
        GITOPS_TASK_TOTAL.labels(task_type="apply", status=status).inc()
        GITOPS_TASK_DURATION.labels(task_type="apply").observe(time.time() - start_time)

        return {
            "success": result.success,
            "deployment_id": deployment_id,
            "pr_number": pr_number,
            "live_url": live_url,
            "error": _sanitize_cli_output(result.stderr) if not result.success else None,
        }

    except Exception as e:
        # Record failure metrics
        GITOPS_TASK_TOTAL.labels(task_type="apply", status="failure").inc()
        GITOPS_TASK_DURATION.labels(task_type="apply").observe(time.time() - start_time)

        logger.error(
            f"Apply failed for deployment {deployment_id}",
            extra={
                "deployment_id": deployment_id,
                "pr_number": pr_number,
                "error": str(e),
            },
        )
        raise


@shared_task(bind=True, base=BaseTask, name="destroy_deployment_gitops")
def destroy_deployment_gitops_task(
    self: BaseTask,
    deployment_id: str,
    pr_number: int,
    repo_full_name: str,
    installation_id: int,
) -> dict[str, Any]:
    """Run terraform destroy via GitOps comment command.

    Triggered by: 'fullrestore destroy' comment on PR.

    Args:
        self: Celery task instance
        deployment_id: Deployment ID
        pr_number: Pull request number
        repo_full_name: Repository in format 'owner/repo'
        installation_id: GitHub App installation ID

    Returns:
        Destroy result with success status
    """
    import time

    from src.metrics import GITOPS_TASK_DURATION, GITOPS_TASK_TOTAL
    from src.models.deployment import DeploymentStatus
    from src.sandbox.docker_runtime import docker_runtime
    from src.services.deployment_service import deployment_service
    from src.services.github_service import github_service
    from src.services.provider_service import provider_service

    start_time = time.time()

    logger.info(
        "Starting destroy for deployment via GitOps",
        extra={
            "deployment_id": deployment_id,
            "pr_number": pr_number,
            "repo_full_name": repo_full_name,
            "installation_id": installation_id,
        },
    )

    try:
        # Get installation access token
        access_token = run_async(github_service.get_installation_access_token(installation_id))

        # Get deployment record
        deployment = run_async(deployment_service.get_deployment(deployment_id))

        if not deployment:
            logger.error(f"Deployment {deployment_id} not found")
            return {
                "success": False,
                "error": "Deployment not found",
                "deployment_id": deployment_id,
            }

        if deployment.status == DeploymentStatus.DESTROYED:
            # Already destroyed, just acknowledge
            comment_body = f"""## ℹ️ Already Destroyed

**Deployment:** `{deployment_id}`

This deployment has already been destroyed.

---
*[FullRestore](https://fullrestore.dev) Native GitOps*
"""
            run_async(
                github_service.create_issue_comment(
                    repo_full_name=repo_full_name,
                    issue_number=pr_number,
                    body=comment_body,
                    access_token=access_token,
                )
            )
            return {
                "success": True,
                "deployment_id": deployment_id,
                "already_destroyed": True,
            }

        # Get provider credentials
        provider_type = _normalize_provider_type(deployment.provider)
        credentials = run_async(
            provider_service.get_decrypted_credentials(
                user_id=str(deployment.user_id),
                provider=provider_type,
            )
        )

        if not credentials:
            logger.error(f"No credentials found for deployment {deployment_id}")
            return {
                "success": False,
                "error": "Provider credentials not found",
                "deployment_id": deployment_id,
            }

        # Update status to DESTROYING
        run_async(
            deployment_service.update_deployment_status(
                deployment_id,
                DeploymentStatus.DESTROYING,
            )
        )

        # Get terraform files - for destroy we need the state, not the files
        # The sandbox will use the S3 backend to find state
        terraform_files = {"main.tf": "# Destroy mode - using remote state"}

        # Run terraform destroy
        result = run_async(
            docker_runtime.execute(
                terraform_files=terraform_files,
                credentials=credentials,
                command="destroy",
                auto_approve=True,
            )
        )

        # Post result as comment
        if result.success:
            comment_body = f"""## 🗑️ Destroy Succeeded

**Deployment:** `{deployment_id}`

All infrastructure has been successfully destroyed.

<details>
<summary>Show Destroy Output</summary>

```
{result.stdout[:10000] if result.stdout else "No output"}
```

</details>

---
*Destroyed by [FullRestore](https://fullrestore.dev) Native GitOps*
"""
            run_async(
                deployment_service.update_deployment_status(
                    deployment_id,
                    DeploymentStatus.DESTROYED,
                )
            )
            GITOPS_TASK_TOTAL.labels(task_type="destroy", status="success").inc()
        else:
            comment_body = f"""## ❌ Destroy Failed

**Deployment:** `{deployment_id}`

### Error

```
{result.stderr[:5000] if result.stderr else "Unknown error"}
```

<details>
<summary>Show Full Output</summary>

```
{result.stdout[:10000] if result.stdout else "No output"}
```

</details>

---
*Comment `fullrestore destroy` to retry*
"""
            run_async(
                deployment_service.update_deployment_status(
                    deployment_id,
                    DeploymentStatus.FAILED,
                    error_message=result.stderr[:500] if result.stderr else "Destroy failed",
                )
            )
            GITOPS_TASK_TOTAL.labels(task_type="destroy", status="failure").inc()

        run_async(
            github_service.create_issue_comment(
                repo_full_name=repo_full_name,
                issue_number=pr_number,
                body=comment_body,
                access_token=access_token,
            )
        )

        GITOPS_TASK_DURATION.labels(task_type="destroy").observe(time.time() - start_time)

        logger.info(
            f"Destroy {'succeeded' if result.success else 'failed'} for deployment {deployment_id}",
            extra={
                "deployment_id": deployment_id,
                "pr_number": pr_number,
                "success": result.success,
            },
        )

        return {
            "success": result.success,
            "deployment_id": deployment_id,
            "pr_number": pr_number,
            "error": result.stderr if not result.success else None,
        }

    except Exception as e:
        GITOPS_TASK_TOTAL.labels(task_type="destroy", status="failure").inc()
        GITOPS_TASK_DURATION.labels(task_type="destroy").observe(time.time() - start_time)

        logger.error(
            f"Destroy failed for deployment {deployment_id}",
            extra={
                "deployment_id": deployment_id,
                "pr_number": pr_number,
                "error": str(e),
            },
        )
        raise


@shared_task(bind=True, base=BaseTask, name="batch_deploy")
def batch_deploy_task(
    self: BaseTask,
    deployments: list[dict[str, Any]],
    user_id: str,
) -> list[dict[str, Any]]:
    """Deploy multiple repositories in parallel.

    Args:
        self: Celery task instance
        deployments: List of deployment configurations
        user_id: User ID

    Returns:
        List of task IDs for each deployment
    """
    logger.info(
        "Starting batch deployment",
        extra={
            "deployment_count": len(deployments),
            "user_id": user_id,
        },
    )

    results = []

    for deployment in deployments:
        try:
            task = deploy_task.delay(
                user_id=user_id,
                repository_url=deployment["repository_url"],
                access_token=deployment["access_token"],
                provider=deployment["provider"],
                provider_credentials=deployment["provider_credentials"],
                branch=deployment.get("branch", "main"),
                env_values=deployment.get("env_values"),
            )

            results.append(
                {
                    "repository_url": deployment["repository_url"],
                    "task_id": task.id,
                    "status": "pending",
                }
            )

        except Exception as e:
            results.append(
                {
                    "repository_url": deployment["repository_url"],
                    "status": "failed",
                    "error": str(e),
                }
            )

    return results


class TierDeploymentError(Exception):
    """Raised when a deployment tier fails."""

    def __init__(self, tier: int, failed_services: list[str], message: str = ""):
        self.tier = tier
        self.failed_services = failed_services
        super().__init__(message or f"Tier {tier} deployment failed: {failed_services}")


def _build_tier_tasks(
    tier_services: list[str],
    deployment_map: dict[str, dict[str, Any]],
    user_id: str,
) -> tuple[list[Any], list[dict[str, str]]]:
    """Build Celery task signatures for a deployment tier.

    Args:
        tier_services: Service names in this tier
        deployment_map: Map of service name to deployment config
        user_id: User ID for deployments

    Returns:
        Tuple of (task signatures, service info dicts)
    """
    tier_tasks = []
    tier_service_info = []

    for service_name in tier_services:
        deployment = deployment_map.get(service_name)
        if not deployment:
            logger.warning(f"Service {service_name} not found in deployment configs, skipping")
            continue

        task_signature = deploy_task.s(
            user_id=user_id,
            repository_url=deployment["repository_url"],
            access_token=deployment["access_token"],
            provider=deployment["provider"],
            provider_credentials=deployment["provider_credentials"],
            branch=deployment.get("branch", "main"),
            env_values=deployment.get("env_values"),
            service_name=service_name,
            source_dir=deployment.get("source_dir"),
            dockerfile_path=deployment.get("dockerfile_path"),
            build_command=deployment.get("build_command"),
            start_command=deployment.get("start_command"),
            exposed_port=deployment.get("exposed_port"),
            deployment_mode=deployment.get("deployment_mode"),
        )
        tier_tasks.append(task_signature)
        tier_service_info.append(
            {
                "service_name": service_name,
                "repository_url": deployment["repository_url"],
            }
        )

    return tier_tasks, tier_service_info


def _process_tier_results(
    results: list[Any],
    tier_service_info: list[dict[str, str]],
    all_task_results: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Process results from a tier's deployments.

    Args:
        results: Raw results from Celery group
        tier_service_info: Service info for each task
        all_task_results: Accumulator for all results (modified in place)

    Returns:
        Tuple of (service results, failed service names)
    """
    tier_service_results = []
    failed_services = []

    for i, result in enumerate(results):
        service_info = tier_service_info[i]
        service_name = service_info["service_name"]

        if isinstance(result, Exception):
            tier_service_results.append(
                {
                    **service_info,
                    "status": "failed",
                    "error": str(result),
                }
            )
            failed_services.append(service_name)
        elif isinstance(result, dict):
            status = result.get("status", "unknown")
            if status in ("deployed", "success", "DEPLOYED"):
                tier_service_results.append(
                    {
                        **service_info,
                        "status": "success",
                        "live_url": result.get("live_url"),
                        "deployment_id": result.get("deployment_id"),
                    }
                )
            else:
                tier_service_results.append(
                    {
                        **service_info,
                        "status": "failed",
                        "error": result.get("error_message", "Deployment failed"),
                    }
                )
                failed_services.append(service_name)
            all_task_results[service_name] = result
        else:
            tier_service_results.append(
                {
                    **service_info,
                    "status": "unknown",
                    "result": str(result),
                }
            )

    return tier_service_results, failed_services


def _execute_tier(
    tier_index: int,
    tier_tasks: list[Any],
    tier_service_info: list[dict[str, str]],
    tier_timeout_seconds: int,
    all_task_results: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Execute a single deployment tier.

    Args:
        tier_index: Index of this tier
        tier_tasks: Celery task signatures
        tier_service_info: Service info for each task
        tier_timeout_seconds: Timeout for the tier
        all_task_results: Accumulator for results

    Returns:
        Tier result dict

    Raises:
        TierDeploymentError: If tier fails or times out
    """
    from celery import group

    tier_group = group(tier_tasks)
    group_result = tier_group.apply_async()

    try:
        results = group_result.get(timeout=tier_timeout_seconds, propagate=False)
    except Exception as e:
        logger.error(
            f"Tier {tier_index} timed out or errored",
            extra={"tier": tier_index, "error": str(e)},
        )
        failed_services = [s["service_name"] for s in tier_service_info]
        raise TierDeploymentError(
            tier=tier_index,
            failed_services=failed_services,
            message=f"Tier {tier_index} timed out: {e}",
        ) from e

    tier_service_results, failed_services = _process_tier_results(results, tier_service_info, all_task_results)

    tier_status = "failed" if failed_services else "success"
    tier_result = {
        "tier": tier_index,
        "services": tier_service_results,
        "status": tier_status,
    }

    if failed_services:
        logger.error(
            f"Tier {tier_index} had failures",
            extra={"tier": tier_index, "failed_services": failed_services},
        )
        raise TierDeploymentError(
            tier=tier_index,
            failed_services=failed_services,
            message=f"Services failed in tier {tier_index}: {failed_services}",
        )

    logger.info(
        f"Tier {tier_index} completed successfully",
        extra={
            "tier": tier_index,
            "services": [s["service_name"] for s in tier_service_results],
        },
    )

    return tier_result


@shared_task(bind=True, base=BaseTask, name="ordered_batch_deploy")
def ordered_batch_deploy_task(
    self: BaseTask,
    deployments: list[dict[str, Any]],
    dependency_order: list[list[str]],
    user_id: str,
    tier_timeout_seconds: int = 600,
) -> dict[str, Any]:
    """Deploy multiple services in dependency order.

    Services are deployed in tiers based on their dependencies:
    - Tier 0: Services with no dependencies (e.g., databases)
    - Tier 1: Services depending on Tier 0 (e.g., API backends)
    - Tier 2: Services depending on Tier 0 or 1 (e.g., frontends)

    Each tier is deployed in parallel. The next tier only starts
    after all services in the current tier succeed.

    Args:
        self: Celery task instance
        deployments: List of deployment configurations, keyed by service name
        dependency_order: List of tiers, each containing service names
            Example: [["postgres", "redis"], ["api"], ["web"]]
        user_id: User ID
        tier_timeout_seconds: Timeout per tier (default 10 minutes)

    Returns:
        Deployment results with per-tier status

    Raises:
        TierDeploymentError: If a tier fails to deploy
    """
    logger.info(
        "Starting ordered batch deployment",
        extra={
            "deployment_count": len(deployments),
            "tier_count": len(dependency_order),
            "user_id": user_id,
            "dependency_order": dependency_order,
        },
    )

    deployment_map = {d.get("service_name", d["repository_url"]): d for d in deployments}
    tier_results: list[dict[str, Any]] = []
    all_task_results: dict[str, dict[str, Any]] = {}

    for tier_index, tier_services in enumerate(dependency_order):
        logger.info(
            f"Starting tier {tier_index} deployment",
            extra={"tier": tier_index, "services": tier_services},
        )

        tier_tasks, tier_service_info = _build_tier_tasks(tier_services, deployment_map, user_id)

        if not tier_tasks:
            logger.info(f"Tier {tier_index} has no services to deploy, continuing")
            tier_results.append({"tier": tier_index, "services": [], "status": "skipped"})
            continue

        tier_result = _execute_tier(tier_index, tier_tasks, tier_service_info, tier_timeout_seconds, all_task_results)
        tier_results.append(tier_result)

    logger.info(
        "Ordered batch deployment completed",
        extra={"tier_count": len(tier_results), "user_id": user_id},
    )

    return {
        "status": "success",
        "tiers": tier_results,
        "service_results": all_task_results,
    }
