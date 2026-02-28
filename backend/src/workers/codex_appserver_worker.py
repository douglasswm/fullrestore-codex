"""Celery worker tasks for Codex App Server turns."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import TYPE_CHECKING
from uuid import UUID

from celery import shared_task

from src.codex_appserver.models import TurnStatus
from src.codex_appserver.turn_repository import codex_turn_repository
from src.metrics import CODEX_APPSERVER_TURN_TOTAL
from src.models.chat import MessageRole
from src.services.chat_service import chat_service
from src.services.security.scrubber import SecretScrubber
from src.workers import BaseTask

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Awaitable

# Thread-local storage for event loop reuse
_thread_local = threading.local()


def run_async[T](coro: Awaitable[T]) -> T:
    """Run async coroutine using a per-thread event loop."""
    loop = getattr(_thread_local, "loop", None)
    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _thread_local.loop = loop
    return loop.run_until_complete(coro)


async def _get_last_assistant_message_id(session_id: UUID) -> UUID | None:
    """Best-effort lookup for latest assistant message ID."""
    total = await chat_service.count_messages(session_id)
    if total <= 0:
        return None

    offset = max(total - 5, 0)
    messages = await chat_service.get_messages(
        session_id=session_id,
        limit=5,
        offset=offset,
    )
    for message in reversed(messages):
        if message.role == MessageRole.ASSISTANT:
            return message.id
    return None


@shared_task(bind=True, base=BaseTask, name="src.workers.codex_appserver_worker.run_codex_turn")
def run_codex_turn(
    self: BaseTask,
    turn_id: str,
    session_id: str,
    user_id: str,
    repository_id: str,
    content: str,
) -> dict[str, str]:
    """Execute a Codex turn by delegating to chat orchestrator flow."""
    from src.api.chat import _generate_response

    turn_uuid = UUID(turn_id)
    session_uuid = UUID(session_id)
    user_uuid = UUID(user_id)
    repository_uuid = UUID(repository_id)

    try:
        run_async(
            _generate_response(
                session_id=session_uuid,
                user_uuid=user_uuid,
                repository_id=repository_uuid,
                user_message_content=content,
            )
        )
        assistant_message_id = run_async(_get_last_assistant_message_id(session_uuid))
        run_async(
            codex_turn_repository.set_status(
                turn_id=turn_uuid,
                status=TurnStatus.COMPLETED,
                assistant_message_id=assistant_message_id,
            )
        )
        CODEX_APPSERVER_TURN_TOTAL.labels(status=TurnStatus.COMPLETED.value).inc()
        logger.info(
            "Codex turn completed",
            extra={
                "turn_id": turn_id,
                "thread_id": session_id,
                "status": TurnStatus.COMPLETED.value,
            },
        )
        return {
            "turn_id": turn_id,
            "status": TurnStatus.COMPLETED.value,
        }
    except Exception as exc:
        sanitized = SecretScrubber.scrub(str(exc))
        run_async(
            codex_turn_repository.set_status(
                turn_id=turn_uuid,
                status=TurnStatus.FAILED,
                error=sanitized,
            )
        )
        CODEX_APPSERVER_TURN_TOTAL.labels(status=TurnStatus.FAILED.value).inc()
        logger.exception(
            "Codex turn failed",
            extra={
                "turn_id": turn_id,
                "thread_id": session_id,
                "status": TurnStatus.FAILED.value,
            },
        )
        raise
