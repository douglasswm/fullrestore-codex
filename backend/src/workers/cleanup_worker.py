"""
Cleanup worker for expired data.
Handles periodic cleanup of old logs, history, and temporary data.
"""

import asyncio
import logging
import threading
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import Any, TypeVar

from celery import shared_task

from src.config.settings import get_settings

logger = logging.getLogger(__name__)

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
    loop = getattr(_thread_local, "loop", None)
    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _thread_local.loop = loop

    return loop.run_until_complete(coro)


@shared_task(name="src.workers.cleanup_worker.cleanup_expired_history")
def cleanup_expired_history() -> dict[str, Any]:
    """Clean up expired deployment history and logs.

    T157 [US5] - Implements 30-day history purge.
    This task runs daily to remove old data based on retention policies.

    Returns:
        Summary of cleanup operation
    """
    from src.config.database import get_db
    from src.services.history_service import HistoryService

    # get_settings() is called for potential future use with configurable retention
    _ = get_settings()

    async def _cleanup() -> int:
        async with get_db() as db:
            service = HistoryService(db)
            return await service.cleanup_expired_history()

    history_deleted = run_async(_cleanup())

    return {
        "status": "completed",
        "logs_deleted": 0,
        "history_deleted": history_deleted,
        "s3_objects_cleaned": 0,
    }


@shared_task(name="src.workers.cleanup_worker.cleanup_deployment_artifacts")
def cleanup_deployment_artifacts(deployment_id: str) -> dict[str, Any]:
    """Clean up artifacts for a deleted deployment.

    Deletes Terraform state, plans, exports, and SBOMs from S3 storage.

    Args:
        deployment_id: The deployment whose artifacts to clean

    Returns:
        Cleanup result with counts and any errors
    """
    from src.config.s3 import get_s3_client
    from src.services.sbom_service import get_sbom_service

    settings = get_settings()
    s3_client = get_s3_client()
    sbom_service = get_sbom_service()

    async def _cleanup_artifacts() -> tuple[int, list[str]]:
        deleted_count = 0
        errors: list[str] = []

        # 1. Delete Terraform state
        state_key = f"states/{deployment_id}/terraform.tfstate"
        try:
            if await s3_client.object_exists(settings.s3_bucket_tfstate, state_key):
                await s3_client.delete_object(settings.s3_bucket_tfstate, state_key)
                deleted_count += 1
                logger.info(f"Deleted Terraform state for {deployment_id}")
        except Exception as e:
            errors.append(f"Failed to delete state: {e}")
            logger.warning(f"Failed to delete Terraform state for {deployment_id}: {e}")

        # 2. Delete Terraform plan
        plan_key = f"plans/{deployment_id}/terraform.tfplan"
        try:
            if await s3_client.object_exists(settings.s3_bucket_tfstate, plan_key):
                await s3_client.delete_object(settings.s3_bucket_tfstate, plan_key)
                deleted_count += 1
                logger.info(f"Deleted Terraform plan for {deployment_id}")
        except Exception as e:
            errors.append(f"Failed to delete plan: {e}")
            logger.warning(f"Failed to delete Terraform plan for {deployment_id}: {e}")

        # 3. Delete any exports
        export_prefix = f"exports/{deployment_id}/"
        try:
            exports = await s3_client.list_objects(settings.s3_bucket_exports, export_prefix)
            for obj in exports:
                key = obj.get("Key")
                if key:
                    await s3_client.delete_object(settings.s3_bucket_exports, key)
                    deleted_count += 1
            if exports:
                logger.info(f"Deleted {len(exports)} exports for {deployment_id}")
        except Exception as e:
            errors.append(f"Failed to delete exports: {e}")
            logger.warning(f"Failed to delete exports for {deployment_id}: {e}")

        # 4. Delete SBOM if exists
        try:
            deleted = await sbom_service.delete_sbom(deployment_id)
            if deleted:
                deleted_count += 1
                logger.info(f"Deleted SBOM for {deployment_id}")
        except Exception as e:
            errors.append(f"Failed to delete SBOM: {e}")
            logger.warning(f"Failed to delete SBOM for {deployment_id}: {e}")

        return deleted_count, errors

    deleted_count, errors = run_async(_cleanup_artifacts())

    return {
        "deployment_id": deployment_id,
        "status": "cleaned" if not errors else "partial",
        "artifacts_removed": deleted_count,
        "errors": errors,
    }


@shared_task(name="src.workers.cleanup_worker.cleanup_old_sboms")
def cleanup_old_sboms(days_to_keep: int = 90) -> dict[str, Any]:
    """Clean up SBOM records older than the retention period.

    Deletes old SBOMs from both S3 and PostgreSQL.

    Args:
        days_to_keep: Number of days to retain SBOMs

    Returns:
        Cleanup result with deleted count
    """
    from src.services.sbom_service import get_sbom_service

    cutoff = datetime.now(UTC) - timedelta(days=days_to_keep)
    sbom_service = get_sbom_service()

    async def _cleanup_sboms() -> int:
        return await sbom_service.cleanup_orphaned_sboms(days_old=days_to_keep)

    try:
        deleted_count = run_async(_cleanup_sboms())
    except Exception as e:
        logger.error(f"Error during SBOM cleanup: {e}")
        deleted_count = 0

    logger.info(f"SBOM cleanup completed: {deleted_count} records deleted (older than {days_to_keep} days)")

    return {
        "status": "completed",
        "sboms_deleted": deleted_count,
        "cutoff_date": cutoff.isoformat(),
    }


@shared_task(name="src.workers.cleanup_worker.cleanup_expired_sessions")
def cleanup_expired_sessions() -> dict[str, Any]:
    """Delete agent sessions that have expired.

    Scheduled to run hourly via Celery beat.

    Returns:
        Cleanup result with deleted count
    """
    from src.repositories.agent_session_repository import agent_session_repository

    async def _cleanup() -> int:
        return await agent_session_repository.delete_expired()

    try:
        deleted_count = run_async(_cleanup())
    except Exception as e:
        logger.error(f"Error during agent session cleanup: {e}")
        deleted_count = 0

    logger.info(f"Cleaned up {deleted_count} expired agent sessions")

    return {
        "status": "completed",
        "sessions_deleted": deleted_count,
    }
