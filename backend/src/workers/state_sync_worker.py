"""
State synchronization Celery worker.
T129 [US3] - Background state sync tasks.
"""

from datetime import UTC, datetime
from typing import Any

from celery import shared_task


@shared_task(
    name="src.workers.state_sync_worker.sync_deployment_state",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def sync_deployment_state(
    self,
    deployment_id: str,
    force: bool = False,
) -> dict[str, Any]:
    """Sync state for a single deployment.

    Args:
        deployment_id: Deployment identifier
        force: Force sync even if recently synced

    Returns:
        Sync result with success status and details
    """
    import asyncio

    async def _sync():
        from src.config.database import get_db
        from src.services.provider_service import provider_service
        from src.services.state_service import StateService

        try:
            async with get_db() as db:
                # Get deployment details
                from sqlalchemy import select

                from src.models.deployment import Deployment

                result = await db.execute(select(Deployment).where(Deployment.id == deployment_id))
                deployment = result.scalars().first()

                if not deployment:
                    return {
                        "success": False,
                        "error": f"Deployment {deployment_id} not found",
                    }

                # Create state service for this request
                state_service = StateService(db)

                # Fetch current state from provider
                provider_state = await provider_service.fetch_resource_state(
                    provider=deployment.provider,
                    resource_id=deployment.resource_id,
                    credentials=deployment.credentials,
                )

                # Update local state
                await state_service.update_state(
                    state_id=deployment_id,
                    new_data=provider_state,
                )

                return {
                    "success": True,
                    "deployment_id": deployment_id,
                    "synced_at": datetime.now(UTC).isoformat(),
                    "state": provider_state,
                }

        except Exception as e:
            return {
                "success": False,
                "deployment_id": deployment_id,
                "error": str(e),
            }

    try:
        return asyncio.get_event_loop().run_until_complete(_sync())
    except RuntimeError:
        # No event loop running
        return asyncio.run(_sync())


@shared_task(name="src.workers.state_sync_worker.sync_all_states")
def sync_all_states() -> dict[str, Any]:
    """Sync infrastructure state for all active deployments.

    This task runs periodically to ensure our database reflects
    the actual state of deployed infrastructure.

    Returns:
        Summary of sync operation
    """
    import asyncio

    async def _sync_all():
        from src.config.database import get_db
        from src.models.deployment import Deployment, DeploymentStatus
        from src.services.state_service import StateService

        results = {
            "status": "completed",
            "deployments_checked": 0,
            "updates_made": 0,
            "errors": [],
            "started_at": datetime.now(UTC).isoformat(),
        }

        try:
            async with get_db() as db:
                from sqlalchemy import select

                # Get all active deployments
                result = await db.execute(select(Deployment).where(Deployment.status == DeploymentStatus.COMPLETED))
                deployments = result.scalars().all()

                state_service = StateService(db)

                for deployment in deployments:
                    results["deployments_checked"] += 1
                    try:
                        await state_service.sync_provider_state(
                            user_id=str(deployment.user_id),
                            provider=deployment.provider,
                            resource_id=deployment.resource_id,
                            deployment_id=str(deployment.id),
                        )
                        results["updates_made"] += 1
                    except Exception as e:
                        results["errors"].append(
                            {
                                "deployment_id": str(deployment.id),
                                "error": str(e),
                            }
                        )

        except Exception as e:
            results["status"] = "failed"
            results["error"] = str(e)

        results["completed_at"] = datetime.now(UTC).isoformat()
        return results

    try:
        return asyncio.get_event_loop().run_until_complete(_sync_all())
    except RuntimeError:
        return asyncio.run(_sync_all())


@shared_task(name="src.workers.state_sync_worker.sync_user_infrastructure")
def sync_user_infrastructure(
    user_id: str,
    schedule_next: bool = False,
) -> dict[str, Any]:
    """Sync all infrastructure for a user.

    Args:
        user_id: User identifier
        schedule_next: Whether to schedule next sync

    Returns:
        Summary of sync operation
    """
    import asyncio

    async def _sync_user():
        from src.config.database import get_db
        from src.models.deployment import Deployment, DeploymentStatus
        from src.services.state_service import StateService

        results = {
            "user_id": user_id,
            "total_synced": 0,
            "successes": [],
            "failures": [],
            "synced_at": datetime.now(UTC).isoformat(),
        }

        try:
            async with get_db() as db:
                from sqlalchemy import select

                # Get all active deployments for user
                result = await db.execute(
                    select(Deployment).where(
                        Deployment.user_id == user_id,
                        Deployment.status == DeploymentStatus.COMPLETED,
                    )
                )
                deployments = result.scalars().all()

                state_service = StateService(db)

                for deployment in deployments:
                    try:
                        await state_service.sync_provider_state(
                            user_id=user_id,
                            provider=deployment.provider,
                            resource_id=deployment.resource_id,
                            deployment_id=str(deployment.id),
                        )
                        results["successes"].append(str(deployment.id))
                    except Exception as e:
                        results["failures"].append(
                            {
                                "deployment_id": str(deployment.id),
                                "error": str(e),
                            }
                        )

                results["total_synced"] = len(results["successes"])

                # Schedule next sync if requested
                if schedule_next:
                    sync_user_infrastructure.apply_async(
                        args=[user_id],
                        kwargs={"schedule_next": True},
                        countdown=900,  # 15 minutes
                    )

        except Exception as e:
            results["error"] = str(e)

        return results

    try:
        return asyncio.get_event_loop().run_until_complete(_sync_user())
    except RuntimeError:
        return asyncio.run(_sync_user())


@shared_task(name="src.workers.state_sync_worker.sync_stale_states")
def sync_stale_states(max_age_minutes: int = 30) -> dict[str, Any]:
    """Sync all states that haven't been synced recently.

    Args:
        max_age_minutes: Maximum age in minutes before state is stale

    Returns:
        Summary of sync operation
    """
    import asyncio

    async def _sync_stale():
        from src.config.database import get_db
        from src.services.state_service import StateService

        results = {
            "synced_count": 0,
            "errors": [],
            "started_at": datetime.now(UTC).isoformat(),
        }

        try:
            async with get_db() as db:
                service = StateService(db)
                stale_states = await service.get_stale_states(max_age_minutes)

                for state in stale_states:
                    try:
                        await service.sync_provider_state(
                            user_id=str(state.user_id),
                            provider=state.provider,
                            resource_id=state.resource_id,
                            deployment_id=str(state.deployment_id),
                        )
                        results["synced_count"] += 1
                    except Exception as e:
                        results["errors"].append(
                            {
                                "state_id": str(state.id),
                                "error": str(e),
                            }
                        )

        except Exception as e:
            results["error"] = str(e)

        results["completed_at"] = datetime.now(UTC).isoformat()
        return results

    try:
        return asyncio.get_event_loop().run_until_complete(_sync_stale())
    except RuntimeError:
        return asyncio.run(_sync_stale())


@shared_task(name="src.workers.state_sync_worker.check_drift_all_users")
def check_drift_all_users() -> dict[str, Any]:
    """Check drift for all active deployments.

    Returns:
        Summary of drift check results
    """
    import asyncio

    async def _check_drift():
        from src.config.database import get_db
        from src.models.deployment import Deployment, DeploymentStatus
        from src.services.state_service import StateService

        results = {
            "total_checked": 0,
            "drifted_count": 0,
            "healthy_count": 0,
            "errors": [],
            "started_at": datetime.now(UTC).isoformat(),
        }

        try:
            async with get_db() as db:
                service = StateService(db)

                from sqlalchemy import select

                deployment_result = await db.execute(
                    select(Deployment).where(Deployment.status == DeploymentStatus.COMPLETED)
                )
                deployments = deployment_result.scalars().all()

                for deployment in deployments:
                    try:
                        drift_result = await service.check_deployment_drift(
                            str(deployment.id),
                            notify_on_drift=True,
                        )

                        results["total_checked"] += 1
                        if drift_result.has_drift:
                            results["drifted_count"] += 1
                        else:
                            results["healthy_count"] += 1

                    except Exception as e:
                        results["errors"].append(
                            {
                                "deployment_id": str(deployment.id),
                                "error": str(e),
                            }
                        )

        except Exception as e:
            results["error"] = str(e)

        results["completed_at"] = datetime.now(UTC).isoformat()
        return results

    try:
        return asyncio.get_event_loop().run_until_complete(_check_drift())
    except RuntimeError:
        return asyncio.run(_check_drift())


# Celery Beat schedule for periodic sync
# Note: This should be configured in celery_config.py
BEAT_SCHEDULE = {
    "sync-stale-states-every-15-minutes": {
        "task": "src.workers.state_sync_worker.sync_stale_states",
        "schedule": 900.0,  # 15 minutes
        "args": [30],  # max_age_minutes
    },
    "check-drift-every-hour": {
        "task": "src.workers.state_sync_worker.check_drift_all_users",
        "schedule": 3600.0,  # 1 hour
    },
}
