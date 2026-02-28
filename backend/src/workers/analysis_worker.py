"""
Analysis worker for async repository analysis.
T059 [US1] - Celery task for background repository analysis.
"""

import asyncio
import threading
from collections.abc import Awaitable
from typing import Any, TypeVar

from celery import shared_task

from src.services.analysis_service import analysis_service
from src.workers import BaseTask

T = TypeVar("T")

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


@shared_task(bind=True, base=BaseTask, name="analyze_repository")
def analyze_repository_task(
    self: BaseTask,
    repo_full_name: str,
    branch: str,
    access_token: str,
    user_id: str,
) -> dict[str, Any]:
    """Analyze a repository asynchronously.

    Args:
        self: Celery task instance
        repo_full_name: Full repository name (owner/repo)
        branch: Branch to analyze
        access_token: GitHub access token
        user_id: User ID for logging

    Returns:
        Analysis result as dict
    """
    self.logger.info(
        "Starting repository analysis",
        extra={
            "repository": repo_full_name,
            "branch": branch,
            "user_id": user_id,
        },
    )

    try:
        # Run async analysis in event loop
        result = run_async(
            analysis_service.analyze_repository(
                repo_full_name=repo_full_name,
                branch=branch,
                access_token=access_token,
            )
        )

        self.logger.info(
            "Repository analysis complete",
            extra={
                "repository": repo_full_name,
                "project_type": result.project_type.value,
                "env_vars_count": len(result.detected_env_vars),
            },
        )

        return result.model_dump()

    except Exception as e:
        self.logger.error(
            "Repository analysis failed",
            extra={
                "repository": repo_full_name,
                "error": str(e),
            },
        )
        raise


@shared_task(bind=True, base=BaseTask, name="batch_analyze_repositories")
def batch_analyze_repositories_task(
    self: BaseTask,
    repositories: list[dict[str, str]],
    access_token: str,
    user_id: str,
) -> list[dict[str, Any]]:
    """Analyze multiple repositories asynchronously.

    Args:
        self: Celery task instance
        repositories: List of dicts with repo_full_name and branch
        access_token: GitHub access token
        user_id: User ID for logging

    Returns:
        List of analysis results
    """
    self.logger.info(
        "Starting batch repository analysis",
        extra={
            "repository_count": len(repositories),
            "user_id": user_id,
        },
    )

    results = []

    for repo in repositories:
        try:
            result = analyze_repository_task.delay(
                repo_full_name=repo["repo_full_name"],
                branch=repo.get("branch", "main"),
                access_token=access_token,
                user_id=user_id,
            )
            results.append(
                {
                    "repo_full_name": repo["repo_full_name"],
                    "task_id": result.id,
                    "status": "pending",
                }
            )
        except Exception as e:
            results.append(
                {
                    "repo_full_name": repo["repo_full_name"],
                    "status": "failed",
                    "error": str(e),
                }
            )

    return results
