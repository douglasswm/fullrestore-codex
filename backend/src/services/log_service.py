"""
Deployment log service.
T069 [US1] - Log management and WebSocket streaming.

Uses Redis pub/sub to bridge Celery workers and FastAPI server for real-time logs.
"""

import asyncio
import contextlib
import json
import logging
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from pydantic import BaseModel

from src.config.settings import get_settings
from src.models.deployment_log import LogType

logger = logging.getLogger(__name__)

# Redis channel prefix for deployment logs
REDIS_LOG_CHANNEL = "deployment:logs:"


class LogEntry(BaseModel):
    """Log entry for deployment."""

    deployment_id: str
    message: str
    log_type: LogType
    timestamp: datetime
    service_name: str | None = None  # For multi-service deployments
    metadata: dict[str, Any] = {}


class LogService:
    """Service for managing deployment logs.

    Uses Redis pub/sub to broadcast logs from Celery workers to FastAPI WebSocket clients.
    """

    def __init__(self) -> None:
        # In-memory log storage (use database in production)
        self._logs: dict[str, list[LogEntry]] = {}
        # Redis client for pub/sub
        self._redis: aioredis.Redis | None = None
        # Track which event loop the Redis connection was created for
        self._redis_loop: asyncio.AbstractEventLoop | None = None

    def _get_redis(self) -> aioredis.Redis:
        """Get or create Redis connection for current event loop."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        # Create new connection if none exists or loop changed
        if self._redis is None or self._redis_loop is not loop:
            settings = get_settings()
            self._redis = aioredis.from_url(str(settings.redis_url))
            self._redis_loop = loop
        return self._redis

    async def log(
        self,
        deployment_id: str,
        message: str,
        log_type: str = "system",
        metadata: dict[str, Any] | None = None,
        service_name: str | None = None,
    ) -> LogEntry:
        """Log a message for a deployment.

        Args:
            deployment_id: Deployment ID
            message: Log message
            log_type: Type of log (stdout, stderr, system)
            metadata: Optional metadata
            service_name: Name of the service (for multi-service deployments)

        Returns:
            Created log entry
        """
        # Extract service_name from metadata if provided there (backward compatibility)
        effective_service_name = service_name
        if not effective_service_name and metadata:
            effective_service_name = metadata.get("service_name")

        entry = LogEntry(
            deployment_id=deployment_id,
            message=message,
            log_type=LogType(log_type) if isinstance(log_type, str) else log_type,
            timestamp=datetime.now(UTC),
            service_name=effective_service_name,
            metadata=metadata or {},
        )

        # Store log in memory
        if deployment_id not in self._logs:
            self._logs[deployment_id] = []
        self._logs[deployment_id].append(entry)

        # Publish to Redis for cross-process communication
        await self._publish_to_redis(deployment_id, entry)

        return entry

    async def _publish_to_redis(
        self,
        deployment_id: str,
        entry: LogEntry,
    ) -> None:
        """Publish log entry to Redis pub/sub.

        Args:
            deployment_id: Deployment ID
            entry: Log entry to publish
        """
        try:
            redis = self._get_redis()
            channel = f"{REDIS_LOG_CHANNEL}{deployment_id}"
            message = {
                "type": "log",
                "deployment_id": deployment_id,
                "line": entry.message,
                "log_type": entry.log_type.value,
                "timestamp": entry.timestamp.isoformat(),
                "service_name": entry.service_name,  # For multi-service deployments
                "metadata": entry.metadata,
            }
            await redis.publish(channel, json.dumps(message))
        except Exception as e:
            logger.warning(f"Failed to publish log to Redis: {e}")

    async def log_stdout(
        self,
        deployment_id: str,
        line: str,
    ) -> LogEntry:
        """Log stdout line."""
        return await self.log(
            deployment_id=deployment_id,
            message=line,
            log_type="stdout",
        )

    async def log_stderr(
        self,
        deployment_id: str,
        line: str,
    ) -> LogEntry:
        """Log stderr line."""
        return await self.log(
            deployment_id=deployment_id,
            message=line,
            log_type="stderr",
        )

    async def log_system(
        self,
        deployment_id: str,
        message: str,
        metadata: dict[str, Any] | None = None,
    ) -> LogEntry:
        """Log system message."""
        return await self.log(
            deployment_id=deployment_id,
            message=message,
            log_type="system",
            metadata=metadata,
        )

    async def get_logs(
        self,
        deployment_id: str,
        limit: int = 100,
        offset: int = 0,
        log_type: LogType | None = None,
    ) -> list[LogEntry]:
        """Get logs for a deployment."""
        logs = self._logs.get(deployment_id, [])

        if log_type:
            logs = [entry for entry in logs if entry.log_type == log_type]

        return logs[offset : offset + limit]

    async def clear_logs(self, deployment_id: str) -> int:
        """Clear logs for a deployment."""
        count = len(self._logs.get(deployment_id, []))
        self._logs.pop(deployment_id, None)
        return count

    async def export_logs(self, deployment_id: str, format: str = "json") -> str:
        """Export logs for a deployment."""
        logs = self._logs.get(deployment_id, [])

        if format == "json":
            return json.dumps(
                [entry.model_dump(mode="json") for entry in logs],
                indent=2,
            )
        else:
            lines = []
            for entry in logs:
                timestamp = entry.timestamp.isoformat()
                lines.append(f"[{timestamp}] [{entry.log_type.value}] {entry.message}")
            return "\n".join(lines)

    async def broadcast_completion(
        self,
        deployment_id: str,
        live_url: str | None = None,
    ) -> None:
        """Broadcast deployment completion to WebSocket clients.

        Args:
            deployment_id: Deployment ID
            live_url: Live URL of the deployed application
        """
        try:
            redis = self._get_redis()
            channel = f"{REDIS_LOG_CHANNEL}{deployment_id}"
            message = {
                "type": "completed",
                "deployment_id": deployment_id,
                "live_url": live_url,
                "timestamp": datetime.now(UTC).isoformat(),
            }
            await redis.publish(channel, json.dumps(message))
        except Exception as e:
            logger.warning(f"Failed to broadcast completion to Redis: {e}")

    async def broadcast_failure(
        self,
        deployment_id: str,
        error: str | None = None,
    ) -> None:
        """Broadcast deployment failure to WebSocket clients.

        Args:
            deployment_id: Deployment ID
            error: Error message
        """
        try:
            redis = self._get_redis()
            channel = f"{REDIS_LOG_CHANNEL}{deployment_id}"
            message = {
                "type": "failed",
                "deployment_id": deployment_id,
                "error": error,
                "timestamp": datetime.now(UTC).isoformat(),
            }
            await redis.publish(channel, json.dumps(message))
        except Exception as e:
            logger.warning(f"Failed to broadcast failure to Redis: {e}")


class WebSocketManager:
    """Manager for WebSocket connections with Redis pub/sub support."""

    def __init__(self) -> None:
        # deployment_id -> list of websocket connections
        self._connections: dict[str, list[Any]] = {}
        # deployment_id -> subscriber task
        self._subscriber_tasks: dict[str, asyncio.Task] = {}
        # Redis client
        self._redis: aioredis.Redis | None = None
        # Track which event loop the Redis connection was created for
        self._redis_loop: asyncio.AbstractEventLoop | None = None

    def _get_redis(self) -> aioredis.Redis:
        """Get or create Redis connection for current event loop."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        # Create new connection if none exists or loop changed
        if self._redis is None or self._redis_loop is not loop:
            settings = get_settings()
            self._redis = aioredis.from_url(str(settings.redis_url))
            self._redis_loop = loop
        return self._redis

    async def connect(
        self,
        deployment_id: str,
        websocket: Any,
    ) -> None:
        """Connect a WebSocket for a deployment."""
        if deployment_id not in self._connections:
            self._connections[deployment_id] = []
            # Start Redis subscriber for this deployment
            await self._start_subscriber(deployment_id)

        self._connections[deployment_id].append(websocket)

    async def disconnect(
        self,
        deployment_id: str,
        websocket: Any,
    ) -> None:
        """Disconnect a WebSocket."""
        if deployment_id in self._connections:
            with contextlib.suppress(ValueError):
                self._connections[deployment_id].remove(websocket)

            if not self._connections[deployment_id]:
                del self._connections[deployment_id]
                # Stop Redis subscriber when no more connections
                await self._stop_subscriber(deployment_id)

    async def _start_subscriber(self, deployment_id: str) -> None:
        """Start Redis subscriber for a deployment."""
        if deployment_id in self._subscriber_tasks:
            return

        async def subscriber():
            try:
                redis = self._get_redis()
                pubsub = redis.pubsub()
                channel = f"{REDIS_LOG_CHANNEL}{deployment_id}"
                await pubsub.subscribe(channel)

                async for message in pubsub.listen():
                    if message["type"] == "message":
                        try:
                            data = json.loads(message["data"])
                            await self.broadcast(deployment_id, data)
                        except Exception as e:
                            logger.warning(f"Failed to process Redis message: {e}")
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.error(f"Redis subscriber error: {e}")

        self._subscriber_tasks[deployment_id] = asyncio.create_task(subscriber())

    async def _stop_subscriber(self, deployment_id: str) -> None:
        """Stop Redis subscriber for a deployment."""
        task = self._subscriber_tasks.pop(deployment_id, None)
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def broadcast(
        self,
        deployment_id: str,
        message: dict[str, Any],
    ) -> None:
        """Broadcast message to all connected clients."""
        if deployment_id not in self._connections:
            return

        message_str = json.dumps(message)
        dead_connections = []

        for websocket in self._connections[deployment_id]:
            try:
                await websocket.send_text(message_str)
            except Exception:
                dead_connections.append(websocket)

        # Clean up dead connections
        for ws in dead_connections:
            await self.disconnect(deployment_id, ws)


# Singleton instances
log_service = LogService()
websocket_manager = WebSocketManager()
