"""
Celery configuration for FullRestore workers.
"""

from celery import Celery

from src.config.settings import get_settings

settings = get_settings()

celery_includes = [
    "src.workers.analysis_worker",
    "src.workers.deployment_worker",
    "src.workers.state_sync_worker",
    "src.workers.cleanup_worker",
    "src.workers.chat_deployment_task",
]
if settings.codex_appserver_enabled:
    celery_includes.append("src.workers.codex_appserver_worker")

# Create Celery app
app = Celery(
    "fullrestore",
    broker=str(settings.redis_url),
    backend=str(settings.redis_url),
    include=celery_includes,
)

# Celery configuration
app.conf.update(
    # Task settings
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # Result backend settings
    result_expires=3600,  # Results expire after 1 hour
    # Task execution settings
    task_acks_late=True,  # Acknowledge after task completion
    task_reject_on_worker_lost=True,
    # Rate limiting defaults
    task_default_rate_limit="100/m",
    # Retry settings
    task_default_retry_delay=5,
    task_max_retries=5,
    # Worker settings
    worker_prefetch_multiplier=1,  # One task per worker at a time
    worker_concurrency=4,
    # Task time limits
    # SDK deployments may take longer due to subprocess startup overhead (12-30s per invocation)
    # See: thoughts/shared/plans/2026-01-26-claude-agent-sdk-migration.md
    task_time_limit=900,  # Hard limit: 15 minutes
    task_soft_time_limit=840,  # Soft limit: 14 minutes (allows cleanup)
    # Task routing
    task_routes={
        "src.workers.analysis_worker.*": {"queue": "analysis"},
        "src.workers.deployment_worker.*": {"queue": "deployment"},
        "src.workers.state_sync_worker.*": {"queue": "state_sync"},
        "src.workers.cleanup_worker.*": {"queue": "cleanup"},
        "src.workers.chat_deployment_task.*": {"queue": "deployment"},
        **(
            {"src.workers.codex_appserver_worker.*": {"queue": "analysis"}}
            if settings.codex_appserver_enabled
            else {}
        ),
    },
    # Queue defaults
    task_default_queue="default",
    # Periodic tasks (celery beat)
    beat_schedule={
        "sync-infrastructure-state": {
            "task": "src.workers.state_sync_worker.sync_all_states",
            "schedule": 300.0,  # Every 5 minutes
        },
        "cleanup-expired-history": {
            "task": "src.workers.cleanup_worker.cleanup_expired_history",
            "schedule": 86400.0,  # Daily
        },
        "cleanup-expired-sessions": {
            "task": "src.workers.cleanup_worker.cleanup_expired_sessions",
            "schedule": 3600.0,  # Every hour
        },
    },
)

if __name__ == "__main__":
    app.start()
