"""Codex App Server adapter service for FullRestore."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID, uuid4

from src.codex_appserver.models import TurnStatus
from src.codex_appserver.turn_repository import codex_turn_repository
from src.metrics import CODEX_APPSERVER_RPC_DURATION, CODEX_APPSERVER_RPC_TOTAL, CODEX_APPSERVER_TURN_TOTAL
from src.models.chat import MessageRole
from src.repositories.deployment_repository import deployment_repository
from src.services.chat_deployment_orchestration_service import (
    PLAN_APPROVED_TURN_CONTENT,
    ChatDeploymentOrchestrationError,
    chat_deployment_orchestration_service,
)
from src.services.chat_service import MAX_MESSAGES_PER_SESSION, chat_service
from src.services.deployment_pr_service import DeploymentPRError, deployment_pr_service
from src.services.deployment_service import deployment_service
from src.services.log_service import log_service
from src.services.repository_service import repository_service
from src.services.security.scrubber import SecretScrubber
from src.workers.codex_appserver_worker import run_codex_turn

logger = logging.getLogger(__name__)


class RPCErrorCode:
    """JSON-RPC compatible error codes used by the app server adapter."""

    PARSE_ERROR = -32700
    INVALID_REQUEST = -32600
    METHOD_NOT_FOUND = -32601
    INVALID_PARAMS = -32602
    INTERNAL_ERROR = -32603
    UNAUTHORIZED = -32001
    FORBIDDEN = -32003
    NOT_FOUND = -32004
    CONFLICT = -32009


_RPC_METHODS = (
    "initialize",
    "repository/list",
    "thread/new",
    "thread/get",
    "thread/list",
    "turn/new",
    "turn/get",
    "turn/cancel",
    "plan/approve",
    "deployment/create_pr",
    "deployment/get",
    "deployment/logs",
    "deployment/pr/get",
    "deployment/pr/approve",
    "item/list",
    "mcp/list_tools",
    "mcp/call_tool",
)
_KNOWN_METHODS = set(_RPC_METHODS)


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


def _parse_uuid(raw: str, key: str) -> UUID:
    """Parse UUID parameter and raise standardized invalid param errors."""
    try:
        return UUID(raw)
    except ValueError as exc:
        raise CodexAppServerError(
            RPCErrorCode.INVALID_PARAMS,
            f"Invalid UUID format for {key}",
        ) from exc


def _parse_user_uuid(user_id: str) -> UUID:
    """Parse authenticated user UUID context."""
    return _parse_uuid(user_id, "user context")


class CodexAppServerService:
    """Codex App Server adapter over existing chat/deployment orchestration."""

    async def handle_rpc(
        self,
        request: dict[str, Any],
        user_id: str,
        github_username: str | None = None,
    ) -> dict[str, Any]:
        """Handle a JSON-RPC request with authenticated user context."""
        request_id = request.get("id")
        method_raw = request.get("method")
        method_label = method_raw if isinstance(method_raw, str) and method_raw in _KNOWN_METHODS else "_unknown"

        with CODEX_APPSERVER_RPC_DURATION.labels(method=method_label).time():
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

                result = await self._dispatch(method, params, user_id, github_username)
                CODEX_APPSERVER_RPC_TOTAL.labels(method=method_label, status="success").inc()
                logger.info(
                    "Codex RPC completed",
                    extra={"method": method, "status": "success", "user_id": user_id},
                )
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": result,
                }

            except CodexAppServerError as exc:
                CODEX_APPSERVER_RPC_TOTAL.labels(method=method_label, status="error").inc()
                logger.warning(
                    "Codex RPC failed",
                    extra={"method": method_raw, "status": "error", "user_id": user_id, "error": exc.message},
                )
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
                CODEX_APPSERVER_RPC_TOTAL.labels(method=method_label, status="error").inc()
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

    async def _dispatch(
        self,
        method: str,
        params: dict[str, Any],
        user_id: str,
        github_username: str | None,
    ) -> dict[str, Any]:
        """Dispatch an RPC method call."""
        if method == "initialize":
            return await self._initialize()
        if method == "repository/list":
            return await self._repository_list(params, user_id)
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
        if method == "plan/approve":
            return await self._plan_approve(params, user_id)
        if method == "deployment/create_pr":
            return await self._deployment_create_pr(params, user_id)
        if method == "deployment/get":
            return await self._deployment_get(params, user_id)
        if method == "deployment/logs":
            return await self._deployment_logs(params, user_id)
        if method == "deployment/pr/get":
            return await self._deployment_pr_get(params, user_id, github_username)
        if method == "deployment/pr/approve":
            return await self._deployment_pr_approve(params, user_id, github_username)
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
                "version": "0.2.0",
            },
            "capabilities": {
                "threads": True,
                "turns": True,
                "items": True,
                "repositories": True,
                "deployment_orchestration": True,
                "deployment_pr_review": True,
                "polling_status": True,
                "mcp_passthrough": True,
                "events_streaming": False,
            },
            "methods": list(_RPC_METHODS),
        }

    async def _repository_list(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """List connected repositories for the authenticated user."""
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

        db_user_id = _parse_user_uuid(user_id)
        repositories, total = await repository_service.get_user_repositories(
            user_id=db_user_id,
            page=page,
            per_page=per_page,
        )

        return {
            "repositories": [
                {
                    "repository_id": str(repo.id),
                    "github_repo_id": repo.github_repo_id,
                    "full_name": repo.github_full_name,
                    "default_branch": repo.default_branch,
                    "project_type": repo.project_type,
                    "last_analyzed_at": repo.last_analyzed_at.isoformat() if repo.last_analyzed_at else None,
                    "created_at": repo.created_at.isoformat(),
                    "updated_at": repo.updated_at.isoformat(),
                }
                for repo in repositories
            ],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "has_more": (page * per_page) < total,
            },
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

        repository_id = _parse_uuid(repository_id_str, "repository_id")
        db_user_id = _parse_user_uuid(user_id)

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
        session_id = _parse_uuid(thread_id, "thread_id")
        db_user_id = _parse_user_uuid(user_id)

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

        db_user_id = _parse_user_uuid(user_id)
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
        """Create a new turn and queue agent processing through Celery."""
        thread_id = _require_str(params, "thread_id")
        content = _require_str(params, "content")

        session_id = _parse_uuid(thread_id, "thread_id")
        db_user_id = _parse_user_uuid(user_id)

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

        record = await self._create_and_queue_turn(
            session_id=session_id,
            user_uuid=db_user_id,
            repository_id=session.repository_id,
            content=content,
            user_message_id=user_message.id,
            method="turn/new",
        )
        return {"turn": record.to_payload()}

    async def _create_and_queue_turn(
        self,
        session_id: UUID,
        user_uuid: UUID,
        repository_id: UUID,
        content: str,
        user_message_id: UUID | None,
        method: str,
    ):
        """Persist a durable turn record and queue execution via Celery."""
        turn_id = uuid4()
        record = await codex_turn_repository.create(
            turn_id=turn_id,
            thread_id=session_id,
            user_id=user_uuid,
            status=TurnStatus.RUNNING,
            user_message_id=user_message_id,
        )
        CODEX_APPSERVER_TURN_TOTAL.labels(status=TurnStatus.RUNNING.value).inc()

        try:
            task = run_codex_turn.delay(
                turn_id=str(turn_id),
                session_id=str(session_id),
                user_id=str(user_uuid),
                repository_id=str(repository_id),
                content=content,
            )
            updated = await codex_turn_repository.set_celery_task_id(turn_id, task.id)
            if updated is not None:
                record = updated
            logger.info(
                "Queued Codex turn",
                extra={
                    "method": method,
                    "thread_id": str(session_id),
                    "turn_id": str(turn_id),
                    "status": "running",
                    "celery_task_id": task.id,
                },
            )
            return record
        except Exception as exc:
            sanitized = SecretScrubber.scrub(str(exc))
            await codex_turn_repository.set_status(
                turn_id=turn_id,
                status=TurnStatus.FAILED,
                error=sanitized,
            )
            CODEX_APPSERVER_TURN_TOTAL.labels(status=TurnStatus.FAILED.value).inc()
            logger.exception(
                "Failed to queue Codex turn",
                extra={
                    "method": method,
                    "thread_id": str(session_id),
                    "turn_id": str(turn_id),
                    "status": "failed",
                },
            )
            raise CodexAppServerError(
                RPCErrorCode.INTERNAL_ERROR,
                "Failed to queue turn",
                {"detail": sanitized},
            ) from exc

    async def _turn_get(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Get durable turn status."""
        turn_id_str = _require_str(params, "turn_id")
        turn_id = _parse_uuid(turn_id_str, "turn_id")
        user_uuid = _parse_user_uuid(user_id)

        record = await codex_turn_repository.get_by_id(turn_id)
        if not record or record.user_id != user_uuid:
            raise CodexAppServerError(
                RPCErrorCode.NOT_FOUND,
                "Turn not found",
            )
        return {"turn": record.to_payload()}

    async def _turn_cancel(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Cancel a running turn and revoke its Celery task."""
        turn_id_str = _require_str(params, "turn_id")
        turn_id = _parse_uuid(turn_id_str, "turn_id")
        user_uuid = _parse_user_uuid(user_id)

        record = await codex_turn_repository.get_by_id(turn_id)
        if not record or record.user_id != user_uuid:
            raise CodexAppServerError(
                RPCErrorCode.NOT_FOUND,
                "Turn not found",
            )

        if record.status == TurnStatus.RUNNING:
            if record.celery_task_id:
                from celery_config import app as celery_app

                try:
                    celery_app.control.revoke(record.celery_task_id, terminate=True, signal="SIGTERM")
                except Exception:
                    logger.exception(
                        "Failed to revoke Codex turn task",
                        extra={"turn_id": str(turn_id), "status": "revoke_failed"},
                    )

            updated = await codex_turn_repository.set_status(
                turn_id=turn_id,
                status=TurnStatus.CANCELLED,
            )
            if updated is not None:
                record = updated
            CODEX_APPSERVER_TURN_TOTAL.labels(status=TurnStatus.CANCELLED.value).inc()

            logger.info(
                "Cancelled Codex turn",
                extra={
                    "method": "turn/cancel",
                    "thread_id": str(record.thread_id),
                    "turn_id": str(turn_id),
                    "status": TurnStatus.CANCELLED.value,
                    "celery_task_id": record.celery_task_id,
                },
            )

        return {"turn": record.to_payload()}

    async def _plan_approve(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Approve plan and queue Terraform generation as a durable turn."""
        thread_id = _require_str(params, "thread_id")
        session_id = _parse_uuid(thread_id, "thread_id")
        user_uuid = _parse_user_uuid(user_id)

        try:
            session = await chat_deployment_orchestration_service.validate_plan_approval(
                session_id=session_id,
                user_uuid=user_uuid,
            )
        except ChatDeploymentOrchestrationError as exc:
            self._raise_chat_orchestration_error(exc)

        record = await self._create_and_queue_turn(
            session_id=session_id,
            user_uuid=user_uuid,
            repository_id=session.repository_id,
            content=PLAN_APPROVED_TURN_CONTENT,
            user_message_id=None,
            method="plan/approve",
        )
        return {"turn": record.to_payload()}

    async def _deployment_create_pr(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Create deployment record and queue GitOps PR flow from an approved thread."""
        thread_id = _require_str(params, "thread_id")
        session_id = _parse_uuid(thread_id, "thread_id")
        user_uuid = _parse_user_uuid(user_id)

        credentials_raw = params.get("credentials")
        if credentials_raw is not None:
            if not isinstance(credentials_raw, dict):
                raise CodexAppServerError(
                    RPCErrorCode.INVALID_PARAMS,
                    "Invalid parameter: credentials must be an object",
                )
            if not all(isinstance(key, str) and isinstance(value, str) for key, value in credentials_raw.items()):
                raise CodexAppServerError(
                    RPCErrorCode.INVALID_PARAMS,
                    "Invalid parameter: credentials keys and values must be strings",
                )

        try:
            result = await chat_deployment_orchestration_service.create_deployment_pr_from_session(
                session_id=session_id,
                user_uuid=user_uuid,
                request_credentials=credentials_raw,
            )
        except ChatDeploymentOrchestrationError as exc:
            self._raise_chat_orchestration_error(exc)

        logger.info(
            "Created deployment from Codex RPC",
            extra={
                "method": "deployment/create_pr",
                "thread_id": str(session_id),
                "deployment_id": str(result.deployment_id),
                "status": result.status,
            },
        )

        return {
            "deployment": {
                "deployment_id": str(result.deployment_id),
                "status": result.status,
                "message": result.message,
            }
        }

    async def _deployment_get(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Get deployment status with GitOps metadata."""
        deployment_id_str = _require_str(params, "deployment_id")
        deployment_id = _parse_uuid(deployment_id_str, "deployment_id")
        user_uuid = _parse_user_uuid(user_id)

        deployment = await deployment_service.get_deployment(deployment_id)
        if not deployment:
            raise CodexAppServerError(RPCErrorCode.NOT_FOUND, "Deployment not found")
        if deployment.user_id != user_uuid:
            raise CodexAppServerError(RPCErrorCode.FORBIDDEN, "Access denied")

        row = await deployment_repository.get_by_id(deployment_id)
        if not row:
            raise CodexAppServerError(RPCErrorCode.NOT_FOUND, "Deployment not found")

        payload = {
            "deployment_id": str(row["id"]),
            "status": row["status"],
            "provider": row["provider"],
            "repository_id": str(row["repository_id"]) if row.get("repository_id") else None,
            "repository_url": row.get("repository_url"),
            "live_url": row.get("live_url"),
            "error_message": row.get("error_message"),
            "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
            "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
            "deployed_at": row["deployed_at"].isoformat() if row.get("deployed_at") else None,
            "gitops": {
                "enabled": bool(row.get("use_gitops")),
                "branch": row.get("gitops_branch"),
                "pull_request_number": row.get("pull_request_number"),
                "pull_request_url": row.get("pull_request_url"),
                "pull_request_status": row.get("pull_request_status"),
                "last_plan_status": row.get("last_plan_status"),
            },
        }
        return {"deployment": payload}

    async def _deployment_logs(self, params: dict[str, Any], user_id: str) -> dict[str, Any]:
        """Get deployment logs with offset pagination."""
        deployment_id = _require_str(params, "deployment_id")
        limit = _optional_int(params, "limit", 100)
        offset = _optional_int(params, "offset", 0)
        if limit < 1 or limit > 1000:
            raise CodexAppServerError(
                RPCErrorCode.INVALID_PARAMS,
                "Invalid parameter: limit must be in [1, 1000]",
            )

        deployment_uuid = _parse_uuid(deployment_id, "deployment_id")
        user_uuid = _parse_user_uuid(user_id)

        deployment = await deployment_service.get_deployment(deployment_uuid)
        if not deployment:
            raise CodexAppServerError(RPCErrorCode.NOT_FOUND, "Deployment not found")
        if deployment.user_id != user_uuid:
            raise CodexAppServerError(RPCErrorCode.FORBIDDEN, "Access denied")

        logs = await log_service.get_logs(
            deployment_id=str(deployment_uuid),
            limit=limit + 1,
            offset=offset,
        )

        has_more = len(logs) > limit
        if has_more:
            logs = logs[:limit]

        return {
            "logs": [
                {
                    "message": log.message,
                    "log_type": log.log_type.value,
                    "timestamp": log.timestamp.isoformat(),
                    "metadata": log.metadata,
                }
                for log in logs
            ],
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": len(logs),
                "has_more": has_more,
            },
        }

    async def _deployment_pr_get(
        self,
        params: dict[str, Any],
        user_id: str,
        github_username: str | None,
    ) -> dict[str, Any]:
        """Get PR review details for a GitOps deployment."""
        deployment_id = _require_str(params, "deployment_id")
        _parse_uuid(deployment_id, "deployment_id")
        user_uuid = _parse_user_uuid(user_id)

        try:
            result = await deployment_pr_service.get_pr_review(
                deployment_id=deployment_id,
                user_uuid=user_uuid,
                github_username=github_username,
            )
        except DeploymentPRError as exc:
            self._raise_deployment_pr_error(exc)

        return {
            "pr": {
                "pr_number": result["pr_number"],
                "pr_url": result["pr_url"],
                "pr_title": result["pr_title"],
                "pr_status": result["pr_status"],
                "files": result["files"],
                "plan_output": result["plan_output"],
            }
        }

    async def _deployment_pr_approve(
        self,
        params: dict[str, Any],
        user_id: str,
        github_username: str | None,
    ) -> dict[str, Any]:
        """Approve and merge deployment PR, then start apply path."""
        deployment_id = _require_str(params, "deployment_id")
        _parse_uuid(deployment_id, "deployment_id")
        user_uuid = _parse_user_uuid(user_id)

        try:
            result = await deployment_pr_service.approve_and_merge_pr(
                deployment_id=deployment_id,
                user_uuid=user_uuid,
                github_username=github_username,
                actor_user_id=user_id,
            )
        except DeploymentPRError as exc:
            self._raise_deployment_pr_error(exc)

        logger.info(
            "Approved deployment PR from Codex RPC",
            extra={
                "method": "deployment/pr/approve",
                "deployment_id": deployment_id,
                "status": "success",
                "merge_sha": result.get("merge_sha"),
            },
        )

        return {
            "success": bool(result.get("success")),
            "merge_sha": result.get("merge_sha"),
            "message": result.get("message", "PR merged successfully."),
        }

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

        session_id = _parse_uuid(thread_id, "thread_id")
        db_user_id = _parse_user_uuid(user_id)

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

    def _raise_chat_orchestration_error(self, exc: ChatDeploymentOrchestrationError) -> None:
        """Map shared chat orchestration error codes to RPC error codes."""
        code_map = {
            "not_found": RPCErrorCode.NOT_FOUND,
            "forbidden": RPCErrorCode.FORBIDDEN,
            "bad_request": RPCErrorCode.INVALID_PARAMS,
            "conflict": RPCErrorCode.CONFLICT,
            "service_unavailable": RPCErrorCode.INTERNAL_ERROR,
        }
        raise CodexAppServerError(
            code_map.get(exc.code, RPCErrorCode.INTERNAL_ERROR),
            exc.message,
        )

    def _raise_deployment_pr_error(self, exc: DeploymentPRError) -> None:
        """Map deployment PR service error codes to RPC error codes."""
        code_map = {
            "not_found": RPCErrorCode.NOT_FOUND,
            "forbidden": RPCErrorCode.FORBIDDEN,
            "bad_request": RPCErrorCode.INVALID_PARAMS,
            "conflict": RPCErrorCode.CONFLICT,
            "unauthorized": RPCErrorCode.UNAUTHORIZED,
            "internal": RPCErrorCode.INTERNAL_ERROR,
        }
        raise CodexAppServerError(
            code_map.get(exc.code, RPCErrorCode.INTERNAL_ERROR),
            exc.message,
        )


# Singleton service used by the API router
codex_appserver_service = CodexAppServerService()
