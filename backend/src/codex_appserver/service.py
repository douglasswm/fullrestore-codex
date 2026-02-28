"""Codex App Server adapter service for FullRestore.

Phase 1 scope:
- JSON-RPC style method dispatch
- Thread mapping to chat sessions
- Turn creation/status with in-memory tracking
- Item listing mapped to chat messages
- MCP passthrough to existing tool handlers

Production limitations for Phase 1:
- Turn state is in-memory only (single-process visibility)
- No event subscription or durable turn/item lifecycle storage yet
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from src.models.chat import MessageRole
from src.services.chat_service import MAX_MESSAGES_PER_SESSION, chat_service
from src.services.security.scrubber import SecretScrubber

logger = logging.getLogger(__name__)


class RPCErrorCode:
    """JSON-RPC compatible error codes used by the app server adapter."""

    PARSE_ERROR = -32700
    INVALID_REQUEST = -32600
    METHOD_NOT_FOUND = -32601
    INVALID_PARAMS = -32602
    INTERNAL_ERROR = -32603
    NOT_FOUND = -32004
    UNAUTHORIZED = -32001
    CONFLICT = -32009


class TurnStatus(str, Enum):
    """Turn lifecycle status for Phase 1 tracking."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class TurnRecord:
    """In-memory record for a running or completed turn."""

    turn_id: str
    thread_id: str
    user_id: str
    status: TurnStatus = TurnStatus.RUNNING
    user_message_id: str | None = None
    assistant_message_id: str | None = None
    error: str | None = None
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    completed_at: str | None = None
    task: asyncio.Task[None] | None = None

    def to_payload(self) -> dict[str, Any]:
        """Serialize turn record to JSON-safe payload."""
        return {
            "turn_id": self.turn_id,
            "thread_id": self.thread_id,
            "status": self.status.value,
            "user_message_id": self.user_message_id,
            "assistant_message_id": self.assistant_message_id,
            "error": self.error,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }


class CodexAppServerError(Exception):
    """Typed exception for JSON-RPC error responses."""

    def __init__(self, code: int, message: str, data: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data or {}


def _require_str(params: dict[str, Any], key: str) -> str:
    """Get required string param or raise invalid params error."""
    value = params.get(key)
    if not isinstance(value, str) or not value:
        raise CodexAppServerError(
            RPCErrorCode.INVALID_PARAMS,
            f"Invalid or missing parameter: {key}",
        )
    return value


def _optional_int(params: dict[str, Any], key: str, default: int) -> int:
    """Get optional integer param with default and validation."""
    value = params.get(key, default)
    if not isinstance(value, int) or value < 0:
        raise CodexAppServerError(
            RPCErrorCode.INVALID_PARAMS,
            f"Invalid parameter: {key} must be a non-negative integer",
        )
    return value


class CodexAppServerService:
    """Phase 1 Codex App Server adapter over existing chat/orchestrator stack."""

    def __init__(self) -> None:
        self._turns: dict[str, TurnRecord] = {}
        self._turn_lock = asyncio.Lock()

    async def handle_rpc(self, request: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Handle a JSON-RPC request with authenticated user context."""
        request_id = request.get("id")

        try:
            method = request.get("method")
            if not isinstance(method, str) or not method:
                raise CodexAppServerError(
                    RPCErrorCode.INVALID_REQUEST,
                    "Missing or invalid 'method'",
                )

            params = request.get("params", {})
            if params is None:
                params = {}
            if not isinstance(params, dict):
                raise CodexAppServerError(
                    RPCErrorCode.INVALID_PARAMS,
                    "Invalid 'params': expected object",
                )

            result = await self._dispatch(method, params, user_id)
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": result,
            }

        except CodexAppServerError as exc:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "data": exc.data,
                },
            }
        except Exception as exc:  # pragma: no cover - defensive catch
            logger.exception("Unhandled Codex App Server error")
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": RPCErrorCode.INTERNAL_ERROR,
                    "message": "Internal error",
                    "data": {"detail": SecretScrubber.scrub(str(exc))},
                },
            }

    async def _dispatch(self, method: str, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Dispatch an RPC method call."""
        if method == "initialize":
            return await self._initialize()
        if method == "thread/new":
            return await self._thread_new(params, user_id)
        if method == "thread/get":
            return await self._thread_get(params, user_id)
        if method == "thread/list":
            return await self._thread_list(params, user_id)
        if method == "turn/new":
            return await self._turn_new(params, user_id)
        if method == "turn/get":
            return await self._turn_get(params, user_id)
        if method == "turn/cancel":
            return await self._turn_cancel(params, user_id)
        if method == "item/list":
            return await self._item_list(params, user_id)
        if method == "mcp/list_tools":
            return await self._mcp_list_tools()
        if method == "mcp/call_tool":
            return await self._mcp_call_tool(params)

        raise CodexAppServerError(
            RPCErrorCode.METHOD_NOT_FOUND,
            f"Unknown method: {method}",
        )

    async def _initialize(self) -> dict[str, Any]:
        """Return adapter capabilities and method surface."""
        return {
            "server": {
                "name": "fullrestore-codex-appserver",
                "version": "0.1.0-phase1",
            },
            "capabilities": {
                "threads": True,
                "turns": True,
                "items": True,
                "mcp_passthrough": True,
                "events_streaming": False,  # Phase 2+
            },
            "methods": [
                "initialize",
                "thread/new",
                "thread/get",
                "thread/list",
                "turn/new",
                "turn/get",
                "turn/cancel",
                "item/list",
                "mcp/list_tools",
                "mcp/call_tool",
            ],
        }

    async def _thread_new(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Create a new thread mapped to chat session."""
        repository_id_str = _require_str(params, "repository_id")
        title_value = params.get("title")
        if title_value is not None and not isinstance(title_value, str):
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid parameter: title must be a string",
            )

        try:
            repository_id = UUID(repository_id_str)
            db_user_id = UUID(user_id)
        except ValueError as exc:
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid UUID format for repository_id or user context",
            ) from exc

        session = await chat_service.create_session(
            user_id=db_user_id,
            repository_id=repository_id,
            title=title_value,
        )

        return {
            "thread": {
                "thread_id": str(session.id),
                "title": session.title,
                "created_at": session.created_at.isoformat(),
                "updated_at": session.updated_at.isoformat(),
            }
        }

    async def _thread_get(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Get a thread (chat session) by ID."""
        thread_id = _require_str(params, "thread_id")

        try:
            session_id = UUID(thread_id)
            db_user_id = UUID(user_id)
        except ValueError as exc:
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid UUID format for thread_id or user context",
            ) from exc

        session = await chat_service.get_session(session_id, db_user_id)
        if not session:
            raise CodexAppServerError(
                RPCErrorCode.NOT_FOUND,
                "Thread not found",
            )

        return {
            "thread": {
                "thread_id": str(session.id),
                "title": session.title,
                "repository_id": str(session.repository_id) if session.repository_id else None,
                "created_at": session.created_at.isoformat(),
                "updated_at": session.updated_at.isoformat(),
            }
        }

    async def _thread_list(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """List threads for the current authenticated user."""
        page = _optional_int(params, "page", 1)
        per_page = _optional_int(params, "per_page", 20)
        if page < 1:
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid parameter: page must be >= 1",
            )
        if per_page < 1 or per_page > 100:
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid parameter: per_page must be in [1, 100]",
            )

        db_user_id = UUID(user_id)
        sessions, total = await chat_service.list_sessions(
            user_id=db_user_id,
            page=page,
            per_page=per_page,
        )

        return {
            "threads": [
                {
                    "thread_id": str(session.id),
                    "title": session.title,
                    "repository_id": str(session.repository_id) if session.repository_id else None,
                    "created_at": session.created_at.isoformat(),
                    "updated_at": session.updated_at.isoformat(),
                }
                for session in sessions
            ],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
            },
        }

    async def _turn_new(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Create a new turn and enqueue agent processing."""
        thread_id = _require_str(params, "thread_id")
        content = _require_str(params, "content")

        try:
            session_id = UUID(thread_id)
            db_user_id = UUID(user_id)
        except ValueError as exc:
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid UUID format for thread_id or user context",
            ) from exc

        session = await chat_service.get_session(session_id, db_user_id)
        if not session:
            raise CodexAppServerError(
                RPCErrorCode.NOT_FOUND,
                "Thread not found",
            )

        if not session.repository_id:
            raise CodexAppServerError(
                RPCErrorCode.CONFLICT,
                "Thread is missing repository_id",
            )

        message_count = await chat_service.count_messages(session_id)
        if message_count >= MAX_MESSAGES_PER_SESSION:
            raise CodexAppServerError(
                RPCErrorCode.CONFLICT,
                f"Thread has reached maximum message limit ({MAX_MESSAGES_PER_SESSION})",
            )

        user_message = await chat_service.add_message(
            session_id=session_id,
            role=MessageRole.USER,
            content=content,
        )

        turn_id = str(uuid4())
        record = TurnRecord(
            turn_id=turn_id,
            thread_id=thread_id,
            user_id=user_id,
            user_message_id=str(user_message.id),
        )

        task = asyncio.create_task(
            self._run_turn(
                record=record,
                session_id=session_id,
                user_uuid=db_user_id,
                repository_id=session.repository_id,
                content=content,
            )
        )
        record.task = task

        async with self._turn_lock:
            self._turns[turn_id] = record

        return {"turn": record.to_payload()}

    async def _run_turn(
        self,
        record: TurnRecord,
        session_id: UUID,
        user_uuid: UUID,
        repository_id: UUID,
        content: str,
    ) -> None:
        """Run orchestrator generation for a turn and update in-memory status."""
        try:
            from src.api.chat import _generate_response

            await _generate_response(
                session_id=session_id,
                user_uuid=user_uuid,
                repository_id=repository_id,
                user_message_content=content,
            )

            assistant_message_id = await self._get_last_assistant_message_id(session_id)
            record.assistant_message_id = assistant_message_id
            record.status = TurnStatus.COMPLETED
            record.completed_at = datetime.now(UTC).isoformat()
        except asyncio.CancelledError:
            record.status = TurnStatus.CANCELLED
            record.completed_at = datetime.now(UTC).isoformat()
            raise
        except Exception as exc:  # pragma: no cover - defensive catch
            record.status = TurnStatus.FAILED
            record.error = SecretScrubber.scrub(str(exc))
            record.completed_at = datetime.now(UTC).isoformat()
            logger.exception("Turn execution failed for turn_id=%s", record.turn_id)
        finally:
            record.task = None

    async def _get_last_assistant_message_id(self, session_id: UUID) -> str | None:
        """Best-effort lookup for the latest assistant message ID."""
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
                return str(message.id)
        return None

    async def _turn_get(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Get turn status."""
        turn_id = _require_str(params, "turn_id")
        record = self._turns.get(turn_id)
        if not record or record.user_id != user_id:
            raise CodexAppServerError(
                RPCErrorCode.NOT_FOUND,
                "Turn not found",
            )
        return {"turn": record.to_payload()}

    async def _turn_cancel(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Cancel a running turn if it exists."""
        turn_id = _require_str(params, "turn_id")
        record = self._turns.get(turn_id)
        if not record or record.user_id != user_id:
            raise CodexAppServerError(
                RPCErrorCode.NOT_FOUND,
                "Turn not found",
            )

        task = record.task
        if task and not task.done():
            task.cancel()
            record.status = TurnStatus.CANCELLED
            record.completed_at = datetime.now(UTC).isoformat()

        return {"turn": record.to_payload()}

    async def _item_list(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """List thread items mapped from chat messages."""
        thread_id = _require_str(params, "thread_id")
        limit = _optional_int(params, "limit", 100)
        offset = _optional_int(params, "offset", 0)
        if limit < 1 or limit > 200:
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid parameter: limit must be in [1, 200]",
            )

        try:
            session_id = UUID(thread_id)
            db_user_id = UUID(user_id)
        except ValueError as exc:
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid UUID format for thread_id or user context",
            ) from exc

        session = await chat_service.get_session(session_id, db_user_id)
        if not session:
            raise CodexAppServerError(
                RPCErrorCode.NOT_FOUND,
                "Thread not found",
            )

        messages = await chat_service.get_messages(session_id=session_id, limit=limit, offset=offset)
        total = await chat_service.count_messages(session_id=session_id)

        items: list[dict[str, Any]] = []
        for message in messages:
            role_value = message.role.value if hasattr(message.role, "value") else str(message.role)
            tool_execs = [te.model_dump(mode="json") for te in (message.tool_executions or [])]

            items.append(
                {
                    "item_id": str(message.id),
                    "item_type": "message",
                    "role": role_value,
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                    "components": message.components or [],
                    "tool_executions": tool_execs,
                }
            )

        return {
            "thread_id": thread_id,
            "items": items,
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": total,
            },
        }

    async def _mcp_list_tools(self) -> dict[str, Any]:
        """List MCP tools from existing FullRestore MCP definitions."""
        from src.mcp.tools import MCP_TOOLS

        return {"tools": MCP_TOOLS}

    async def _mcp_call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        """Execute an MCP tool through existing handler mapping."""
        tool_name = _require_str(params, "name")
        arguments_raw = params.get("arguments", {})
        if arguments_raw is None:
            arguments_raw = {}
        if not isinstance(arguments_raw, dict):
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid parameter: arguments must be an object",
            )

        from src.mcp.tools import TOOL_HANDLERS

        handler = TOOL_HANDLERS.get(tool_name)
        if handler is None:
            raise CodexAppServerError(
                RPCErrorCode.NOT_FOUND,
                f"Unknown MCP tool: {tool_name}",
            )

        result = await handler(**arguments_raw)
        return {
            "tool_name": tool_name,
            "result": result,
        }


# Singleton service used by the API router
codex_appserver_service = CodexAppServerService()

