"""
Celery worker base classes and utilities.
"""

import asyncio
import threading
from abc import ABC
from collections.abc import Callable
from functools import wraps
from typing import Any, ParamSpec, TypeVar

import structlog
from celery import Task

logger = structlog.get_logger()

P = ParamSpec("P")
R = TypeVar("R")

# Thread-local storage for event loop reuse across async operations
_thread_local = threading.local()


class BaseTask(Task, ABC):
    """
    Base class for all FullRestore Celery tasks.
    Provides common functionality like logging, error handling, and retries.
    """

    # Override these in subclasses
    autoretry_for: tuple = (Exception,)
    retry_backoff = True
    retry_backoff_max = 600  # 10 minutes
    retry_jitter = True
    max_retries = 5

    def on_failure(self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any) -> None:
        """Handle task failure."""
        logger.error(
            "task_failed",
            task_name=self.name,
            task_id=task_id,
            error=str(exc),
            error_type=type(exc).__name__,
        )

    def on_retry(self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any) -> None:
        """Handle task retry."""
        logger.warning(
            "task_retrying",
            task_name=self.name,
            task_id=task_id,
            retry_count=self.request.retries,
            error=str(exc),
        )

    def on_success(self, retval: Any, task_id: str, args: tuple, kwargs: dict) -> None:
        """Handle task success."""
        logger.info(
            "task_succeeded",
            task_name=self.name,
            task_id=task_id,
        )


def async_task[**P, R](func: Callable[P, R]) -> Callable[P, R]:
    """
    Decorator to run async functions in Celery tasks.
    Reuses event loop within a thread to avoid asyncpg connection pool issues.
    """

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        # Get or create an event loop for this thread
        loop = getattr(_thread_local, "loop", None)
        if loop is None or loop.is_closed():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            _thread_local.loop = loop

        return loop.run_until_complete(func(*args, **kwargs))

    return wrapper


class TaskResult:
    """Standardized task result container."""

    def __init__(
        self,
        success: bool,
        data: dict[str, Any] | None = None,
        error: str | None = None,
        error_code: str | None = None,
    ) -> None:
        self.success = success
        self.data = data or {}
        self.error = error
        self.error_code = error_code

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        result = {
            "success": self.success,
            "data": self.data,
        }
        if self.error:
            result["error"] = self.error
            result["error_code"] = self.error_code
        return result

    @classmethod
    def ok(cls, data: dict[str, Any] | None = None) -> "TaskResult":
        """Create a successful result."""
        return cls(success=True, data=data)

    @classmethod
    def fail(cls, error: str, error_code: str = "task_error") -> "TaskResult":
        """Create a failed result."""
        return cls(success=False, error=error, error_code=error_code)
