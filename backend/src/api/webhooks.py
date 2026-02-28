"""
Webhooks API router.
Handles GitHub App installation and repository events.
T147 [US4] - Push event handling for auto-deploy functionality.
T200 [GitOps] - Atlantis webhook handling for plan/apply events.
T200 Phase 0 - Redis-backed idempotency for webhook deduplication.

Security Hardening (Phase 1.4):
- GitHub IP allowlist enforced in production
- Timestamp validation (reject webhooks >5min old)
- Redis required for idempotency (no in-memory fallback)
- Audit logging for all webhook events
"""

import hashlib
import hmac
import logging
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from typing import Any

import redis.asyncio as aioredis
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, status

from src.config.settings import get_settings

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = logging.getLogger(__name__)

# Redis key and TTL for webhook idempotency
WEBHOOK_DELIVERIES_KEY = "webhook:processed_deliveries"
WEBHOOK_DELIVERY_TTL = 86400  # 24 hours

# Maximum age for webhook timestamps (5 minutes)
MAX_WEBHOOK_AGE_SECONDS = 300


@asynccontextmanager
async def get_redis() -> AsyncGenerator[aioredis.Redis, None]:
    """Get Redis connection for webhook idempotency.

    Yields:
        Redis connection
    """
    settings = get_settings()
    redis = await aioredis.from_url(
        str(settings.redis_url),
        encoding="utf-8",
        decode_responses=True,
    )
    try:
        yield redis
    finally:
        await redis.aclose()


async def is_duplicate_delivery(delivery_id: str) -> bool:
    """Check if a webhook delivery has already been processed.

    Uses Redis for cross-instance idempotency. Redis is required in production.

    Args:
        delivery_id: GitHub X-GitHub-Delivery header value

    Returns:
        True if delivery was already processed

    Raises:
        HTTPException: If Redis is unavailable in production
    """
    if not delivery_id:
        return False

    settings = get_settings()

    try:
        async with get_redis() as redis:
            return await redis.sismember(WEBHOOK_DELIVERIES_KEY, delivery_id)
    except Exception as e:
        if settings.is_production:
            logger.error(f"Redis unavailable for idempotency check: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Webhook processing temporarily unavailable",
            ) from e
        else:
            logger.warning(f"Redis unavailable for idempotency check (dev mode, allowing): {e}")
            return False


async def mark_delivery_processed(delivery_id: str) -> None:
    """Mark a webhook delivery as processed.

    Stores in Redis with 24-hour TTL. Redis is required in production.

    Args:
        delivery_id: GitHub X-GitHub-Delivery header value

    Raises:
        HTTPException: If Redis is unavailable in production
    """
    if not delivery_id:
        return

    settings = get_settings()

    try:
        async with get_redis() as redis:
            await redis.sadd(WEBHOOK_DELIVERIES_KEY, delivery_id)
            await redis.expire(WEBHOOK_DELIVERIES_KEY, WEBHOOK_DELIVERY_TTL)
    except Exception as e:
        if settings.is_production:
            logger.error(f"Redis unavailable for marking delivery: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Webhook processing temporarily unavailable",
            ) from e
        else:
            logger.warning(f"Redis unavailable for marking delivery (dev mode, ignoring): {e}")


def verify_github_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify GitHub webhook signature.

    Args:
        payload: Raw request body
        signature: X-Hub-Signature-256 header value
        secret: Webhook secret

    Returns:
        True if signature is valid
    """
    if not signature.startswith("sha256="):
        return False

    expected_signature = hmac.new(
        secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(f"sha256={expected_signature}", signature)


def _audit_log_webhook(
    event_type: str,
    delivery_id: str | None,
    client_ip: str | None,
    success: bool,
    details: dict[str, Any] | None = None,
) -> None:
    """Log webhook event for audit purposes.

    Args:
        event_type: GitHub event type
        delivery_id: X-GitHub-Delivery header
        client_ip: Client IP address
        success: Whether webhook was processed successfully
        details: Optional additional details
    """
    log_data = {
        "audit_type": "webhook",
        "event_type": event_type,
        "delivery_id": delivery_id,
        "client_ip": client_ip,
        "success": success,
        "timestamp": time.time(),
    }
    if details:
        log_data["details"] = details

    if success:
        logger.info(f"Webhook processed: {event_type}", extra=log_data)
    else:
        logger.warning(f"Webhook failed: {event_type}", extra=log_data)


@router.post("/github")
async def github_webhook(
    request: Request,
    x_github_event: str = Header(..., alias="X-GitHub-Event"),
    x_hub_signature_256: str = Header(None, alias="X-Hub-Signature-256"),
    x_github_delivery: str | None = Header(None, alias="X-GitHub-Delivery"),
) -> dict[str, Any]:
    """Handle GitHub webhook events.

    Processes installation, repository, and push events from GitHub.
    Implements FR-036 (auto-redeploy) and FR-037 (commit tracking).

    Security:
    - Signature verification (HMAC-SHA256)
    - GitHub IP allowlist (via middleware in production)
    - Timestamp validation (reject webhooks >5min old)
    - Audit logging
    """
    settings = get_settings()
    client_ip = request.client.host if request.client else None

    # Get raw body for signature verification
    body = await request.body()

    # Verify signature - required in production, optional in development
    if settings.github_webhook_secret:
        if not x_hub_signature_256:
            _audit_log_webhook(x_github_event, x_github_delivery, client_ip, False, {"reason": "missing_signature"})
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing webhook signature",
            )

        if not verify_github_signature(body, x_hub_signature_256, settings.github_webhook_secret):
            _audit_log_webhook(x_github_event, x_github_delivery, client_ip, False, {"reason": "invalid_signature"})
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature",
            )
    elif settings.is_production:
        # In production, webhook secret MUST be configured
        _audit_log_webhook(x_github_event, x_github_delivery, client_ip, False, {"reason": "no_secret_configured"})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook secret not configured",
        )
    else:
        logger.warning("Webhook signature verification skipped (development mode)")

    # Parse JSON payload
    try:
        payload = await request.json()
    except Exception as e:
        _audit_log_webhook(x_github_event, x_github_delivery, client_ip, False, {"reason": "invalid_json"})
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        ) from e

    # Timestamp validation - reject old webhooks (replay attack protection)
    # GitHub includes a timestamp in some events; we also check against delivery time
    if settings.is_production:
        # Check for webhook timestamp in common locations
        webhook_timestamp = None
        if "timestamp" in payload:
            with suppress(ValueError, TypeError):
                webhook_timestamp = int(payload["timestamp"])
        elif "head_commit" in payload and "timestamp" in payload["head_commit"]:
            try:
                from datetime import datetime

                ts_str = payload["head_commit"]["timestamp"]
                dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                webhook_timestamp = int(dt.timestamp())
            except (ValueError, TypeError):
                pass

        if webhook_timestamp:
            current_time = int(time.time())
            age = current_time - webhook_timestamp
            if age > MAX_WEBHOOK_AGE_SECONDS:
                _audit_log_webhook(
                    x_github_event,
                    x_github_delivery,
                    client_ip,
                    False,
                    {"reason": "webhook_too_old", "age_seconds": age},
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Webhook timestamp too old",
                )

    # Handle different event types
    if x_github_event == "installation":
        result = await handle_installation_event(payload)
        _audit_log_webhook(x_github_event, x_github_delivery, client_ip, True, {"action": payload.get("action")})
        return result
    elif x_github_event == "installation_repositories":
        result = await handle_installation_repositories_event(payload)
        _audit_log_webhook(x_github_event, x_github_delivery, client_ip, True, {"action": payload.get("action")})
        return result
    elif x_github_event == "push":
        result = await handle_push_event(payload, x_github_delivery)
        _audit_log_webhook(
            x_github_event,
            x_github_delivery,
            client_ip,
            True,
            {"repository": payload.get("repository", {}).get("full_name")},
        )
        return result
    elif x_github_event == "pull_request":
        result = await handle_pull_request_event(payload, x_github_delivery)
        _audit_log_webhook(
            x_github_event,
            x_github_delivery,
            client_ip,
            True,
            {
                "action": payload.get("action"),
                "pr_number": payload.get("pull_request", {}).get("number"),
            },
        )
        return result
    elif x_github_event == "issue_comment":
        result = await handle_issue_comment_event(payload, x_github_delivery)
        _audit_log_webhook(
            x_github_event,
            x_github_delivery,
            client_ip,
            True,
            {
                "action": payload.get("action"),
                "issue_number": payload.get("issue", {}).get("number"),
            },
        )
        return result
    elif x_github_event == "ping":
        _audit_log_webhook(x_github_event, x_github_delivery, client_ip, True)
        return {"message": "pong"}
    else:
        _audit_log_webhook(x_github_event, x_github_delivery, client_ip, True, {"unhandled": True})
        logger.info(f"Unhandled GitHub event: {x_github_event}")
        return {"message": f"Event {x_github_event} acknowledged but not processed"}


def _extract_repos_for_sync(repositories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract repository data for database sync from webhook payload.

    Args:
        repositories: List of repository objects from GitHub webhook

    Returns:
        List of dicts with id, full_name, default_branch for sync
    """
    return [
        {
            "id": r.get("id"),
            "full_name": r.get("full_name"),
            "default_branch": "main",  # Not provided in webhook payload
        }
        for r in repositories
        if r.get("id") and r.get("full_name")
    ]


async def handle_installation_event(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle GitHub App installation/uninstallation events."""
    from src.services.repository_service import repository_service
    from src.services.user_service import user_service

    action = payload.get("action")
    installation = payload.get("installation", {})
    installation_id = installation.get("id")
    account = installation.get("account", {})
    account_login = account.get("login")
    account_type = account.get("type")  # "User" or "Organization"
    account_id = account.get("id")
    account_avatar = account.get("avatar_url")

    logger.info(
        f"GitHub App installation event: action={action}, installation_id={installation_id}, account={account_login}"
    )

    if action == "created":
        repositories = payload.get("repositories", [])
        repo_count = len(repositories)

        logger.info(
            f"GitHub App installed by {account_login} ({account_type}) with access to {repo_count} repositories"
        )

        # Create/update user and sync repos (only for User accounts, not Organizations)
        if account_type == "User" and account_id:
            try:
                user = await user_service.upsert_user(
                    github_id=account_id,
                    github_username=account_login,
                    email=None,
                    avatar_url=account_avatar,
                )
                logger.info(f"Created/updated user from webhook: {account_login} (db_id={user.id})")

                # Save installation ID to user record
                if installation_id:
                    from src.config.database import get_db_for_user

                    async with get_db_for_user(user.id) as conn:
                        await conn.execute(
                            "UPDATE users SET github_app_installation_id = $1, updated_at = NOW() WHERE id = $2",
                            installation_id,
                            user.id,
                        )
                    logger.info(f"Saved installation {installation_id} for user {account_login}")

                repos_data = _extract_repos_for_sync(repositories)
                if repos_data:
                    await repository_service.sync_repositories(user.id, repos_data)
                    logger.info(f"Synced {len(repos_data)} repositories for {account_login}")

            except Exception as e:
                logger.error(f"Failed to persist user/repos from webhook: {e}")

        return {
            "message": "Installation recorded",
            "installation_id": installation_id,
            "account": account_login,
            "repository_count": repo_count,
        }

    if action == "deleted":
        logger.info(f"GitHub App uninstalled by {account_login}")

        # Clear installation ID from user record
        if account_type == "User" and account_id:
            try:
                user = await user_service.get_by_github_id(account_id)
                if user:
                    from src.config.database import get_db_for_user

                    async with get_db_for_user(user.id) as conn:
                        await conn.execute(
                            "UPDATE users SET github_app_installation_id = NULL, updated_at = NOW() WHERE id = $1",
                            user.id,
                        )
                    logger.info(f"Cleared installation ID for user {account_login}")
            except Exception as e:
                logger.error(f"Failed to clear installation ID: {e}")

        return {
            "message": "Installation removed",
            "installation_id": installation_id,
            "account": account_login,
        }

    if action == "suspend":
        logger.info(f"GitHub App suspended by {account_login}")
        return {"message": "Installation suspended", "installation_id": installation_id}

    if action == "unsuspend":
        logger.info(f"GitHub App unsuspended by {account_login}")
        return {"message": "Installation unsuspended", "installation_id": installation_id}

    return {"message": f"Installation action '{action}' acknowledged"}


async def handle_installation_repositories_event(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle repository added/removed from installation."""
    from src.services.repository_service import repository_service
    from src.services.user_service import user_service

    action = payload.get("action")
    installation = payload.get("installation", {})
    installation_id = installation.get("id")
    account = installation.get("account", {})
    account_id = account.get("id")
    account_type = account.get("type")

    if action == "added":
        repos_added = payload.get("repositories_added", [])
        repo_names = [r.get("full_name") for r in repos_added]
        logger.info(f"Repositories added to installation {installation_id}: {repo_names}")

        # Sync newly added repositories (only for User accounts)
        if account_type == "User" and account_id:
            try:
                user = await user_service.get_by_github_id(account_id)
                if user:
                    repos_data = _extract_repos_for_sync(repos_added)
                    if repos_data:
                        await repository_service.sync_repositories(user.id, repos_data)
                        logger.info(f"Synced {len(repos_data)} added repositories for user {account_id}")
            except Exception as e:
                logger.error(f"Failed to sync added repositories: {e}")

        return {"message": "Repositories added", "repositories": repo_names}

    if action == "removed":
        repos_removed = payload.get("repositories_removed", [])
        repo_names = [r.get("full_name") for r in repos_removed]
        logger.info(f"Repositories removed from installation {installation_id}: {repo_names}")
        # Note: We keep repositories in DB to preserve deployment history
        return {"message": "Repositories removed", "repositories": repo_names}

    return {"message": f"Repository action '{action}' acknowledged"}


async def handle_push_event(
    payload: dict[str, Any],
    delivery_id: str | None = None,
) -> dict[str, Any]:
    """Handle push events for auto-deploy functionality.

    Implements FR-036: Automatic redeployment on push to default branch.
    Implements FR-037: Track commit SHA and message for deployments.

    Args:
        payload: Webhook payload
        delivery_id: GitHub delivery ID for idempotency

    Returns:
        Response message with deployment info if triggered
    """
    repo = payload.get("repository", {})
    repo_full_name = repo.get("full_name")
    # repo_id is available but not currently used; kept for future auto-deploy DB lookup
    _repo_id = repo.get("id")
    default_branch = repo.get("default_branch", "main")
    ref = payload.get("ref", "")
    pusher = payload.get("pusher", {}).get("name")

    # Extract commit information (FR-037)
    head_commit = payload.get("head_commit", {})
    commit_sha = head_commit.get("id") or payload.get("after")
    commit_message = head_commit.get("message", "")

    # Extract branch name from ref (refs/heads/main -> main)
    branch = ref.replace("refs/heads/", "") if ref.startswith("refs/heads/") else ref

    logger.info(
        f"Push event: {repo_full_name} branch={branch} by={pusher} commit={commit_sha[:7] if commit_sha else 'unknown'}"
    )

    # Check idempotency using Redis-backed delivery tracking
    if delivery_id:
        if await is_duplicate_delivery(delivery_id):
            logger.info(f"Duplicate webhook delivery {delivery_id}, skipping")
            return {
                "message": "Push event already processed",
                "repository": repo_full_name,
                "branch": branch,
                "duplicate": True,
            }

        # Mark this delivery as processed
        await mark_delivery_processed(delivery_id)

    # Check if push is to default branch (FR-036)
    is_default_branch = branch == default_branch

    response: dict[str, Any] = {
        "message": "Push event received",
        "repository": repo_full_name,
        "branch": branch,
        "is_default_branch": is_default_branch,
    }

    # Add commit info to response (FR-037)
    if commit_sha:
        response["commit_sha"] = commit_sha
    if commit_message:
        response["commit_message"] = commit_message[:100]  # Truncate long messages

    # Only trigger auto-deploy for pushes to default branch
    if not is_default_branch:
        logger.debug(f"Push to non-default branch {branch}, skipping auto-deploy (default: {default_branch})")
        return response

    # Installation ID for GitHub App token (required for auto-deploy)
    installation = payload.get("installation", {})
    installation_id = installation.get("id")

    if installation_id:
        response["installation_id"] = installation_id

    logger.info(
        f"Push to default branch detected for {repo_full_name}, "
        f"commit={commit_sha[:7] if commit_sha else 'unknown'}: {commit_message[:50]}"
    )

    # Query database for deployments with auto_deploy_enabled for this repo
    from src.config.database import get_db
    from src.services.github_service import github_service
    from src.utils.credential_encryption import decrypt_token, encrypt_credentials
    from src.workers.deployment_worker import webhook_redeploy_task

    triggered_count = 0
    response["auto_deploy_eligible"] = False

    try:
        async with get_db() as conn:
            # Find deployments for this repo with auto_deploy enabled
            # Match by github_full_name in repositories table
            deployments = await conn.fetch(
                """
                SELECT d.id, d.user_id, d.provider, d.branch,
                       r.github_full_name,
                       pc.encrypted_token
                FROM deployments d
                JOIN repositories r ON d.repository_id = r.id
                LEFT JOIN provider_credentials pc ON d.user_id = pc.user_id AND d.provider = pc.provider
                WHERE r.github_full_name = $1
                  AND d.auto_deploy_enabled = true
                  AND d.status = 'live'
                  AND d.branch = $2
                """,
                repo_full_name,
                branch,
            )

            if not deployments:
                logger.debug(f"No auto-deploy deployments found for {repo_full_name}:{branch}")
                return response

            response["auto_deploy_eligible"] = True

            for deployment in deployments:
                try:
                    # Get access token from installation
                    if not installation_id:
                        logger.warning(
                            f"No installation_id in webhook, cannot get access token for deployment {deployment['id']}"
                        )
                        continue

                    access_token = await github_service.get_installation_access_token(installation_id)

                    # Get encrypted credentials from DB and prepare for Celery
                    encrypted_token_bytes = deployment["encrypted_token"]
                    if not encrypted_token_bytes:
                        logger.warning(f"No provider credentials found for deployment {deployment['id']}, skipping")
                        continue

                    # Decrypt the token from DB storage format
                    decrypted_token = decrypt_token(encrypted_token_bytes)

                    # Build provider-specific credentials dict
                    provider = deployment["provider"]
                    if provider == "digitalocean":
                        credentials_dict = {"do_token": decrypted_token}
                    elif provider == "cloudflare":
                        credentials_dict = {"cf_api_token": decrypted_token}
                    else:
                        logger.warning(f"Unknown provider {provider} for deployment {deployment['id']}")
                        continue

                    # Encrypt credentials for Celery transport
                    encrypted_for_celery = encrypt_credentials(credentials_dict)

                    # Trigger redeployment task
                    webhook_redeploy_task.delay(
                        deployment_id=str(deployment["id"]),
                        user_id=str(deployment["user_id"]),
                        repository_url=deployment["github_full_name"],
                        access_token=access_token,
                        provider=provider,
                        provider_credentials=encrypted_for_celery,
                        branch=deployment["branch"],
                        commit_sha=commit_sha or "",
                        commit_message=commit_message[:200] if commit_message else "",
                    )
                    triggered_count += 1
                    logger.info(f"Triggered auto-deploy for deployment {deployment['id']}")

                except Exception as e:
                    logger.error(f"Failed to trigger auto-deploy for deployment {deployment['id']}: {e}")

    except Exception as e:
        logger.error(f"Error checking auto-deploy deployments for {repo_full_name}: {e}")

    response["auto_deploy_triggered"] = triggered_count

    return response


# =============================================================================
# Native GitOps Webhooks (PR-based Plan/Apply)
# =============================================================================


async def handle_pull_request_event(
    payload: dict[str, Any],
    delivery_id: str | None = None,
) -> dict[str, Any]:
    """Handle pull_request.opened, synchronize, closed events for GitOps.

    Implements Native GitOps workflow:
    - PR opened/synchronized -> Run terraform plan
    - PR merged -> Run terraform apply

    Args:
        payload: Webhook payload
        delivery_id: GitHub delivery ID for idempotency

    Returns:
        Response dict with action taken
    """
    from src.services.deployment_service import deployment_service
    from src.workers.deployment_worker import apply_deployment_task, plan_deployment_task

    action = payload.get("action")
    pr = payload.get("pull_request", {})
    repo = payload.get("repository", {})
    installation = payload.get("installation", {})

    pr_number = pr.get("number")
    repo_full_name = repo.get("full_name")
    installation_id = installation.get("id")
    pr_head_branch = pr.get("head", {}).get("ref", "")

    logger.info(
        f"PR event: {action} for PR #{pr_number} in {repo_full_name}",
        extra={
            "action": action,
            "pr_number": pr_number,
            "repo": repo_full_name,
            "head_branch": pr_head_branch,
        },
    )

    # Check idempotency
    if delivery_id:
        if await is_duplicate_delivery(delivery_id):
            logger.info(f"Duplicate PR webhook delivery {delivery_id}, skipping")
            return {
                "status": "ignored",
                "reason": "duplicate_delivery",
                "pr_number": pr_number,
            }
        await mark_delivery_processed(delivery_id)

    # Check if this PR is a FullRestore deployment PR
    # FullRestore PRs have branches like "fullrestore/deploy-<id>-<timestamp>"
    if not pr_head_branch.startswith("fullrestore/deploy"):
        logger.debug(f"PR #{pr_number} is not a FullRestore deployment PR, ignoring")
        return {
            "status": "ignored",
            "reason": "not_fullrestore_pr",
            "pr_number": pr_number,
            "branch": pr_head_branch,
        }

    # Look up the deployment by PR number
    deployment = await deployment_service.get_by_pr_number(
        repo_full_name=repo_full_name,
        pr_number=pr_number,
    )

    if not deployment:
        logger.warning(f"No deployment found for PR #{pr_number} in {repo_full_name}")
        return {
            "status": "ignored",
            "reason": "deployment_not_found",
            "pr_number": pr_number,
        }

    deployment_id = str(deployment.id)

    if action in ("opened", "synchronize", "reopened"):
        # Trigger plan on PR open or new commits pushed
        if not installation_id:
            logger.error(f"No installation_id in PR webhook for {repo_full_name}")
            return {
                "status": "error",
                "reason": "missing_installation_id",
                "pr_number": pr_number,
            }

        plan_deployment_task.delay(
            deployment_id=deployment_id,
            pr_number=pr_number,
            repo_full_name=repo_full_name,
            installation_id=installation_id,
        )

        logger.info(f"Triggered plan for deployment {deployment_id} on PR #{pr_number}")
        return {
            "status": "plan_queued",
            "deployment_id": deployment_id,
            "pr_number": pr_number,
        }

    elif action == "closed" and pr.get("merged"):
        # Trigger apply when PR is merged
        if not installation_id:
            logger.error(f"No installation_id in PR webhook for {repo_full_name}")
            return {
                "status": "error",
                "reason": "missing_installation_id",
                "pr_number": pr_number,
            }

        apply_deployment_task.delay(
            deployment_id=deployment_id,
            pr_number=pr_number,
            repo_full_name=repo_full_name,
            installation_id=installation_id,
        )

        logger.info(f"Triggered apply for deployment {deployment_id} on PR #{pr_number} merge")
        return {
            "status": "apply_queued",
            "deployment_id": deployment_id,
            "pr_number": pr_number,
        }

    elif action == "closed":
        # PR closed without merge - no action needed
        logger.info(f"PR #{pr_number} closed without merge, no action taken")
        return {
            "status": "ignored",
            "reason": "pr_closed_without_merge",
            "pr_number": pr_number,
        }

    # Other actions (labeled, assigned, etc.) - just acknowledge
    return {
        "status": "acknowledged",
        "action": action,
        "pr_number": pr_number,
    }


async def handle_issue_comment_event(
    payload: dict[str, Any],
    delivery_id: str | None = None,
) -> dict[str, Any]:
    """Handle 'fullrestore plan' and 'fullrestore apply' commands in PR comments.

    Commands:
    - 'fullrestore plan' -> Re-run terraform plan
    - 'fullrestore apply' -> Run terraform apply (without merge)

    Args:
        payload: Webhook payload
        delivery_id: GitHub delivery ID for idempotency

    Returns:
        Response dict with action taken
    """
    from src.services.deployment_service import deployment_service
    from src.workers.deployment_worker import (
        apply_deployment_task,
        destroy_deployment_gitops_task,
        plan_deployment_task,
    )

    action = payload.get("action")

    # Only process newly created comments
    if action != "created":
        return {"status": "ignored", "reason": "not_comment_created"}

    comment = payload.get("comment", {})
    issue = payload.get("issue", {})
    repo = payload.get("repository", {})
    installation = payload.get("installation", {})

    comment_body = comment.get("body", "").strip().lower()
    issue_number = issue.get("number")
    repo_full_name = repo.get("full_name")
    installation_id = installation.get("id")

    # Check if this is a PR (issues don't have pull_request key unless it's a PR)
    if "pull_request" not in issue:
        return {"status": "ignored", "reason": "not_a_pr"}

    logger.info(
        f"Issue comment on PR #{issue_number} in {repo_full_name}: {comment_body[:50]}",
        extra={
            "pr_number": issue_number,
            "repo": repo_full_name,
            "comment": comment_body[:100],
        },
    )

    # Check idempotency
    if delivery_id:
        if await is_duplicate_delivery(delivery_id):
            logger.info(f"Duplicate comment webhook delivery {delivery_id}, skipping")
            return {
                "status": "ignored",
                "reason": "duplicate_delivery",
                "pr_number": issue_number,
            }
        await mark_delivery_processed(delivery_id)

    # Check for FullRestore commands
    if comment_body not in ("fullrestore plan", "fullrestore apply", "fullrestore destroy"):
        return {
            "status": "ignored",
            "reason": "not_fullrestore_command",
            "pr_number": issue_number,
        }

    # Look up the deployment by PR number
    deployment = await deployment_service.get_by_pr_number(
        repo_full_name=repo_full_name,
        pr_number=issue_number,
    )

    if not deployment:
        logger.warning(f"No deployment found for PR #{issue_number} in {repo_full_name}")
        return {
            "status": "ignored",
            "reason": "deployment_not_found",
            "pr_number": issue_number,
        }

    deployment_id = str(deployment.id)

    if not installation_id:
        logger.error(f"No installation_id in comment webhook for {repo_full_name}")
        return {
            "status": "error",
            "reason": "missing_installation_id",
            "pr_number": issue_number,
        }

    if comment_body == "fullrestore plan":
        plan_deployment_task.delay(
            deployment_id=deployment_id,
            pr_number=issue_number,
            repo_full_name=repo_full_name,
            installation_id=installation_id,
        )

        logger.info(f"Triggered plan via comment for deployment {deployment_id}")
        return {
            "status": "plan_queued",
            "deployment_id": deployment_id,
            "pr_number": issue_number,
            "triggered_by": "comment",
        }

    elif comment_body == "fullrestore apply":
        apply_deployment_task.delay(
            deployment_id=deployment_id,
            pr_number=issue_number,
            repo_full_name=repo_full_name,
            installation_id=installation_id,
        )

        logger.info(f"Triggered apply via comment for deployment {deployment_id}")
        return {
            "status": "apply_queued",
            "deployment_id": deployment_id,
            "pr_number": issue_number,
            "triggered_by": "comment",
        }

    elif comment_body == "fullrestore destroy":
        destroy_deployment_gitops_task.delay(
            deployment_id=deployment_id,
            pr_number=issue_number,
            repo_full_name=repo_full_name,
            installation_id=installation_id,
        )

        logger.info(f"Triggered destroy via comment for deployment {deployment_id}")
        return {
            "status": "destroy_queued",
            "deployment_id": deployment_id,
            "pr_number": issue_number,
            "triggered_by": "comment",
        }

    return {"status": "ignored", "reason": "unknown_command"}


# =============================================================================
# Atlantis Webhooks (Phase 5 - GitOps) - DEPRECATED
# =============================================================================
# NOTE: These endpoints are deprecated in favor of Native GitOps above.
# They will be removed in a future release.


@router.post("/atlantis", deprecated=True)
async def atlantis_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    """Handle Atlantis webhook events (plan complete, apply complete, etc.).

    DEPRECATED: This endpoint is deprecated. Use Native GitOps (PR webhooks) instead.
    Atlantis has been removed because it only supports 1 GitHub App installation.

    Atlantis sends webhooks when plan/apply operations complete. This handler
    updates deployment status and triggers self-correcting AI when plans fail.
    """
    import warnings

    warnings.warn(
        "Atlantis webhook endpoint is deprecated. Use Native GitOps instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    logger.warning("Deprecated Atlantis webhook endpoint called")
    from src.services.deployment_service import deployment_service

    payload = await request.json()

    event_type = payload.get("event_type")
    repo = payload.get("repo", {})
    pull_request = payload.get("pull_request", {})
    plan_status = payload.get("status")

    repo_full_name = f"{repo.get('owner')}/{repo.get('name')}"
    pr_number = pull_request.get("number")

    logger.info(f"Atlantis webhook: {event_type} for PR #{pr_number}")

    # Find deployment by PR number
    deployment = await deployment_service.get_by_pr_number(
        repo_full_name=repo_full_name,
        pr_number=pr_number,
    )

    if not deployment:
        logger.warning(f"No deployment found for PR #{pr_number} in {repo_full_name}")
        return {"status": "ignored", "reason": "deployment_not_found"}

    deployment_id = str(deployment.id)

    if event_type == "plan_complete":
        # Store plan output
        plan_output = payload.get("plan_output", "")

        await deployment_service.update_gitops_fields(
            deployment_id=deployment_id,
            last_plan_output=plan_output,
            last_plan_status=plan_status,  # "success" or "failure"
        )

        if plan_status == "failure":
            # Trigger self-correcting AI (Phase 6)
            background_tasks.add_task(
                handle_plan_failure,
                deployment_id=deployment_id,
                plan_output=plan_output,
            )

        logger.info(
            f"Plan {plan_status} for deployment {deployment_id}",
            extra={"deployment_id": deployment_id, "pr_number": pr_number},
        )

    elif event_type == "apply_complete":
        from src.models.deployment import DeploymentStatus

        if plan_status == "success":
            # Extract outputs from apply result
            apply_output = payload.get("apply_output", {})
            live_url = apply_output.get("live_url")

            await deployment_service.update_deployment_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.LIVE,
                live_url=live_url,
            )
            logger.info(f"Apply succeeded for deployment {deployment_id}")
        else:
            error_message = payload.get("error", "Apply failed")
            await deployment_service.update_deployment_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.FAILED,
                error_message=error_message,
            )
            logger.error(f"Apply failed for deployment {deployment_id}: {error_message}")

    return {"status": "processed", "deployment_id": deployment_id}


async def handle_plan_failure(deployment_id: str, plan_output: str) -> None:
    """Background task to handle plan failures with self-correcting AI.

    Uses the SelfCorrectionService to analyze failures and attempt fixes.
    """
    from uuid import UUID

    from src.config.database import get_db
    from src.repositories.deployment_repository import deployment_repository
    from src.services.deployment_service import deployment_service
    from src.services.github_service import github_service
    from src.services.self_correction_service import self_correction_service

    logger.info(f"Plan failure handler triggered for deployment {deployment_id}")

    # Get current correction attempts
    attempts = await deployment_service.increment_correction_attempts(deployment_id)

    if attempts > self_correction_service.MAX_CORRECTION_ATTEMPTS:
        logger.warning(
            f"Max correction attempts ({self_correction_service.MAX_CORRECTION_ATTEMPTS}) "
            f"reached for deployment {deployment_id}"
        )
        return

    # Get deployment details
    db_deployment = await deployment_repository.get_by_id(UUID(deployment_id))
    if not db_deployment:
        logger.error(f"Deployment {deployment_id} not found")
        return

    if not db_deployment.get("use_gitops") or not db_deployment.get("gitops_branch"):
        logger.warning(f"Deployment {deployment_id} is not a GitOps deployment")
        return

    # Get repository info
    repo_id = db_deployment.get("repository_id")
    async with get_db() as conn:
        repo_row = await conn.fetchrow(
            "SELECT github_full_name FROM repositories WHERE id = $1",
            repo_id,
        )

    if not repo_row:
        logger.error(f"Repository not found for deployment {deployment_id}")
        return

    repo_full_name = repo_row["github_full_name"]
    branch_name = db_deployment["gitops_branch"]

    # Get GitHub access token
    # For now, we need to get it from the user's installation
    user_id = db_deployment.get("user_id")
    async with get_db() as conn:
        user_row = await conn.fetchrow(
            "SELECT github_username FROM users WHERE id = $1",
            user_id,
        )

    if not user_row or not user_row.get("github_username"):
        logger.error(f"User not found for deployment {deployment_id}")
        return

    github_username = user_row["github_username"]
    installation = await github_service.get_installation_for_user(github_username)
    if not installation:
        logger.error(f"GitHub installation not found for user {github_username}")
        return

    access_token = await github_service.get_installation_access_token(installation["id"])

    # Get current Terraform files from the PR branch
    # For now, we'll use a simplified approach - in production, fetch from GitHub
    terraform_files: dict[str, str] = {}

    terraform_path = f"terraform/fullrestore/{deployment_id}"
    try:
        # Try to get the main.tf file
        file_response = await github_service.get_file_content_with_sha(
            repo_full_name=repo_full_name,
            file_path=f"{terraform_path}/main.tf",
            branch=branch_name,
            access_token=access_token,
        )
        import base64

        content = base64.b64decode(file_response["content"]).decode("utf-8")
        terraform_files[f"{terraform_path}/main.tf"] = content
    except Exception as e:
        logger.warning(f"Could not fetch Terraform files: {e}")

    if not terraform_files:
        logger.warning("No Terraform files found to analyze")
        return

    # Attempt self-correction
    max_attempts = self_correction_service.MAX_CORRECTION_ATTEMPTS
    logger.info(f"Self-correction attempt {attempts}/{max_attempts} for deployment {deployment_id}")

    try:
        success = await self_correction_service.handle_plan_failure(
            deployment_id=deployment_id,
            plan_output=plan_output,
            current_terraform=terraform_files,
            repo_full_name=repo_full_name,
            branch_name=branch_name,
            access_token=access_token,
            attempt=attempts,
        )

        if success:
            logger.info(f"Self-correction succeeded for deployment {deployment_id}")
        else:
            logger.info(f"Self-correction could not fix deployment {deployment_id}")

    except Exception as e:
        logger.error(f"Self-correction failed for deployment {deployment_id}: {e}")


# =============================================================================
# GitHub Atlantis Proxy (Phase 3 - Multi-tenant Webhook Routing)
# =============================================================================

# Rate limiting state - per-user concurrent operations
# In production, this should use Redis for distributed state
_user_operation_counts: dict[str, int] = {}
MAX_CONCURRENT_OPERATIONS = 10


async def _get_user_operation_count(user_id: str) -> int:
    """Get current operation count for a user."""
    settings = get_settings()

    try:
        async with get_redis() as redis:
            count = await redis.get(f"webhook_ops:{user_id}")
            return int(count) if count else 0
    except Exception as e:
        if settings.is_production:
            raise
        logger.warning(f"Redis unavailable for operation count (dev mode): {e}")
        return _user_operation_counts.get(user_id, 0)


async def _increment_user_operations(user_id: str) -> int:
    """Increment and return operation count for a user."""
    settings = get_settings()

    try:
        async with get_redis() as redis:
            # Use a short TTL so counts reset automatically
            key = f"webhook_ops:{user_id}"
            count = await redis.incr(key)
            await redis.expire(key, 300)  # 5 minute TTL
            return int(count)
    except Exception:
        if settings.is_production:
            raise
        _user_operation_counts[user_id] = _user_operation_counts.get(user_id, 0) + 1
        return _user_operation_counts[user_id]


async def _decrement_user_operations(user_id: str) -> None:
    """Decrement operation count for a user."""
    settings = get_settings()

    try:
        async with get_redis() as redis:
            key = f"webhook_ops:{user_id}"
            await redis.decr(key)
    except Exception:
        if settings.is_production:
            raise
        if user_id in _user_operation_counts and _user_operation_counts[user_id] > 0:
            _user_operation_counts[user_id] -= 1


@router.post("/github/atlantis-proxy", deprecated=True)
async def github_atlantis_proxy(
    request: Request,
    x_github_event: str = Header(..., alias="X-GitHub-Event"),
    x_hub_signature_256: str = Header(None, alias="X-Hub-Signature-256"),
    x_github_delivery: str | None = Header(None, alias="X-GitHub-Delivery"),
) -> dict[str, Any]:
    """Proxy GitHub webhooks to internal Atlantis instance with multi-tenant rate limiting.

    DEPRECATED: This endpoint is deprecated. Use Native GitOps (PR webhooks) instead.
    Atlantis has been removed because it only supports 1 GitHub App installation.
    Configure your GitHub App to send webhooks directly to /webhooks/github.

    This endpoint:
    1. Validates GitHub signature
    2. Extracts user/installation from webhook payload
    3. Enforces per-user rate limits (max concurrent operations)
    4. Proxies to internal Atlantis instance
    5. Returns 429 when user exceeds limits

    Security:
    - GitHub IP allowlist enforced via middleware in production
    - Signature verification required
    - Per-user rate limiting prevents resource abuse
    """
    import warnings

    warnings.warn(
        "Atlantis proxy endpoint is deprecated. Configure webhooks to /webhooks/github instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    logger.warning("Deprecated Atlantis proxy endpoint called")
    settings = get_settings()
    client_ip = request.client.host if request.client else None

    # Get raw body for signature verification and proxying
    body = await request.body()

    # Verify GitHub signature
    if settings.github_webhook_secret:
        if not x_hub_signature_256:
            _audit_log_webhook(
                x_github_event,
                x_github_delivery,
                client_ip,
                False,
                {"reason": "missing_signature", "target": "atlantis-proxy"},
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing webhook signature",
            )

        if not verify_github_signature(body, x_hub_signature_256, settings.github_webhook_secret):
            _audit_log_webhook(
                x_github_event,
                x_github_delivery,
                client_ip,
                False,
                {"reason": "invalid_signature", "target": "atlantis-proxy"},
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature",
            )
    elif settings.is_production:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook secret not configured",
        )

    # Parse payload to extract user/installation info
    try:
        payload = await request.json()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        ) from e

    # Extract user identifier from installation
    installation = payload.get("installation", {})
    installation_id = installation.get("id")

    if not installation_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook missing installation ID",
        )

    # Use installation_id as user identifier for rate limiting
    # In a full implementation, resolve this to actual user_id from database
    user_id = f"installation_{installation_id}"

    # Check rate limit
    current_ops = await _get_user_operation_count(user_id)
    if current_ops >= MAX_CONCURRENT_OPERATIONS:
        _audit_log_webhook(
            x_github_event,
            x_github_delivery,
            client_ip,
            False,
            {"reason": "rate_limited", "user_id": user_id, "current_ops": current_ops},
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: {current_ops}/{MAX_CONCURRENT_OPERATIONS} concurrent operations",
            headers={"Retry-After": "60"},
        )

    # Increment operation count
    await _increment_user_operations(user_id)

    try:
        # Proxy to internal Atlantis instance
        import httpx

        atlantis_url = settings.atlantis_url.rstrip("/")
        proxy_url = f"{atlantis_url}/events"

        headers = {
            "Content-Type": "application/json",
            "X-GitHub-Event": x_github_event,
        }
        if x_hub_signature_256:
            headers["X-Hub-Signature-256"] = x_hub_signature_256
        if x_github_delivery:
            headers["X-GitHub-Delivery"] = x_github_delivery

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                proxy_url,
                content=body,
                headers=headers,
            )

        _audit_log_webhook(
            x_github_event,
            x_github_delivery,
            client_ip,
            response.status_code < 400,
            {
                "target": "atlantis-proxy",
                "user_id": user_id,
                "atlantis_status": response.status_code,
            },
        )

        return {
            "status": "proxied",
            "atlantis_status": response.status_code,
            "delivery_id": x_github_delivery,
        }

    except httpx.RequestError as e:
        _audit_log_webhook(
            x_github_event,
            x_github_delivery,
            client_ip,
            False,
            {"reason": "atlantis_unavailable", "error": str(e)},
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Atlantis instance unavailable",
        ) from e
    finally:
        # Always decrement operation count
        await _decrement_user_operations(user_id)
