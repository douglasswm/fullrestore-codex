"""
Chat WebSocket manager for real-time streaming.

Uses Redis pub/sub for horizontal scaling across multiple API server instances.
"""

import asyncio
import contextlib
import json
import logging
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from fastapi import WebSocket

from src.config.settings import get_settings
from src.services.security.scrubber import SecretScrubber

logger = logging.getLogger(__name__)

# Redis channel prefix for chat streaming
REDIS_CHAT_CHANNEL = "chat:stream:"


class ChatWebSocketManager:
    """Manager for WebSocket connections with Redis pub/sub support.

    This enables horizontal scaling by broadcasting messages through Redis
    rather than only to locally connected WebSockets.
    """

    def __init__(self) -> None:
        # session_id -> list of websocket connections
        self._connections: dict[str, list[WebSocket]] = {}
        # session_id -> subscriber task
        self._subscriber_tasks: dict[str, asyncio.Task] = {}
        # Redis client
        self._redis: aioredis.Redis | None = None

    def _get_redis(self) -> aioredis.Redis:
        """Get or create Redis connection."""
        if self._redis is None:
            settings = get_settings()
            self._redis = aioredis.from_url(str(settings.redis_url))
        return self._redis

    async def connect(
        self,
        session_id: str,
        websocket: WebSocket,
    ) -> None:
        """Connect a WebSocket for a chat session.

        Args:
            session_id: Chat session ID
            websocket: WebSocket connection
        """
        if session_id not in self._connections:
            self._connections[session_id] = []
            # Start Redis subscriber for this session
            await self._start_subscriber(session_id)

        self._connections[session_id].append(websocket)
        logger.info(f"WebSocket connected for session {session_id}")

    async def disconnect(
        self,
        session_id: str,
        websocket: WebSocket,
    ) -> None:
        """Disconnect a WebSocket from a chat session.

        Args:
            session_id: Chat session ID
            websocket: WebSocket connection
        """
        if session_id in self._connections:
            with contextlib.suppress(ValueError):
                self._connections[session_id].remove(websocket)

            if not self._connections[session_id]:
                del self._connections[session_id]
                # Stop Redis subscriber when no more connections
                await self._stop_subscriber(session_id)

        logger.info(f"WebSocket disconnected from session {session_id}")

    async def _start_subscriber(self, session_id: str) -> None:
        """Start Redis subscriber for a chat session.

        Args:
            session_id: Chat session ID
        """
        if session_id in self._subscriber_tasks:
            return

        async def subscriber():
            try:
                redis = self._get_redis()
                pubsub = redis.pubsub()
                channel = f"{REDIS_CHAT_CHANNEL}{session_id}"
                await pubsub.subscribe(channel)

                async for message in pubsub.listen():
                    if message["type"] == "message":
                        try:
                            data = json.loads(message["data"])
                            await self._broadcast_local(session_id, data)
                        except Exception as e:
                            logger.warning(f"Failed to process Redis message: {e}")
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.error(f"Redis subscriber error for session {session_id}: {e}")

        self._subscriber_tasks[session_id] = asyncio.create_task(subscriber())

    async def _stop_subscriber(self, session_id: str) -> None:
        """Stop Redis subscriber for a chat session.

        Args:
            session_id: Chat session ID
        """
        task = self._subscriber_tasks.pop(session_id, None)
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def _broadcast_local(
        self,
        session_id: str,
        message: dict[str, Any],
    ) -> None:
        """Broadcast message to locally connected WebSocket clients.

        Args:
            session_id: Chat session ID
            message: Message to broadcast
        """
        if session_id not in self._connections:
            return

        message_str = json.dumps(message)
        dead_connections: list[WebSocket] = []

        for websocket in self._connections[session_id]:
            try:
                await websocket.send_text(message_str)
            except Exception:
                dead_connections.append(websocket)

        # Clean up dead connections
        for ws in dead_connections:
            await self.disconnect(session_id, ws)

    async def _publish(
        self,
        session_id: str,
        event_type: str,
        data: dict[str, Any] | None = None,
    ) -> None:
        """Publish an event to Redis for a session.

        Args:
            session_id: Chat session ID
            event_type: Type of event (token, complete, error, etc.)
            data: Additional event data
        """
        try:
            redis = self._get_redis()
            channel = f"{REDIS_CHAT_CHANNEL}{session_id}"
            message = {
                "type": event_type,
                "timestamp": datetime.now(UTC).isoformat(),
                **(data or {}),
            }
            await redis.publish(channel, json.dumps(message))
        except Exception as e:
            logger.warning(f"Failed to publish {event_type} to Redis: {e}")

    async def publish_token(self, session_id: str, token: str) -> None:
        """Publish a streaming token to Redis."""
        await self._publish(session_id, "token", {"content": token})

    async def publish_complete(
        self,
        session_id: str,
        message_id: str,
        full_content: str,
        components: list[dict[str, Any]] | None = None,
    ) -> None:
        """Publish stream completion to Redis."""
        data: dict[str, Any] = {"message_id": message_id, "content": full_content}
        if components:
            data["components"] = components
        await self._publish(session_id, "complete", data)

    async def publish_error(self, session_id: str, error: str) -> None:
        """Publish error to Redis.

        SECURITY: Error messages are scrubbed to prevent leaking secrets.
        """
        # Scrub any potential secrets from error message
        sanitized_error = SecretScrubber.scrub(error)
        await self._publish(session_id, "error", {"error": sanitized_error})

    async def send_heartbeat(self, session_id: str) -> None:
        """Send heartbeat to keep connection alive."""
        await self._publish(session_id, "heartbeat")

    # =========================================================================
    # Deployment Events
    # =========================================================================

    async def publish_deployment_update(
        self,
        session_id: str,
        deployment_id: str,
        total_cost: float,
        resource_count: int,
        status: str,
    ) -> None:
        """Publish deployment update event."""
        await self._publish(
            session_id,
            "deployment_update",
            {
                "deployment_id": deployment_id,
                "total_cost": total_cost,
                "resource_count": resource_count,
                "status": status,
            },
        )

    async def publish_deployment_started(
        self,
        session_id: str,
        deployment_id: str,
        total_resources: int,
    ) -> None:
        """Publish deployment started event."""
        await self._publish(
            session_id,
            "deployment_started",
            {
                "deployment_id": deployment_id,
                "total_resources": total_resources,
            },
        )

    async def publish_deployment_progress(
        self,
        session_id: str,
        deployment_id: str,
        current_resource: str,
        completed: int,
        total: int,
        message: str,
    ) -> None:
        """Publish deployment progress event."""
        await self._publish(
            session_id,
            "deployment_progress",
            {
                "deployment_id": deployment_id,
                "current_resource": current_resource,
                "completed": completed,
                "total": total,
                "message": message,
            },
        )

    async def publish_deployment_complete(
        self,
        session_id: str,
        deployment_id: str,
        live_urls: dict[str, str],
    ) -> None:
        """Publish deployment completion event."""
        await self._publish(
            session_id,
            "deployment_complete",
            {"deployment_id": deployment_id, "live_urls": live_urls},
        )

    async def publish_deployment_failed(
        self,
        session_id: str,
        deployment_id: str,
        error: str,
        failed_resource: str | None = None,
    ) -> None:
        """Publish deployment failure event.

        SECURITY: Error messages are scrubbed to prevent leaking secrets.
        """
        # Scrub any potential secrets from error message
        sanitized_error = SecretScrubber.scrub(error)
        await self._publish(
            session_id,
            "deployment_failed",
            {
                "deployment_id": deployment_id,
                "error": sanitized_error,
                "failed_resource": failed_resource,
            },
        )

    # =========================================================================
    # Agent Status Events
    # =========================================================================

    async def publish_agent_status(
        self,
        session_id: str,
        status: str,
        phase: str | None = None,
        message: str | None = None,
    ) -> None:
        """Publish agent status update event."""
        await self._publish(
            session_id,
            "agent_status",
            {"status": status, "phase": phase, "message": message},
        )

    async def publish_tool_execution(
        self,
        session_id: str,
        tool_name: str,
        status: str,
        inputs: dict[str, Any] | None = None,
        output: str | None = None,
        error: str | None = None,
    ) -> None:
        """Publish tool execution event.

        Args:
            session_id: Chat session ID
            tool_name: Name of the tool being executed
            status: Execution status ("pending", "running", "success", "error")
            inputs: Tool input parameters
            output: Tool output (for completed executions)
            error: Error message (for failed executions)
        """
        tool_item = {
            "id": f"tool-{datetime.now(UTC).timestamp()}",
            "tool_name": tool_name,
            "inputs": inputs or {},
            "output": output,
            "status": status,
            "started_at": datetime.now(UTC).isoformat(),
            "completed_at": datetime.now(UTC).isoformat() if status in ("success", "error") else None,
            "error_message": error,
        }
        await self._publish(
            session_id,
            "tool_execution",
            {"tool": tool_item},
        )

    async def publish_deployment_phase(
        self,
        session_id: str,
        phase: str,
        message: str | None = None,
    ) -> None:
        """Publish deployment phase change event.

        Args:
            session_id: Chat session ID
            phase: Current phase (planning, validating, applying, verifying, completed, failed)
            message: Optional status message
        """
        await self._publish(
            session_id,
            "deployment_phase",
            {"phase": phase, "message": message},
        )

    async def publish_proposal(
        self,
        session_id: str,
        proposal: dict[str, Any],
    ) -> None:
        """Publish infrastructure proposal data.

        Args:
            session_id: Chat session ID
            proposal: Proposal data dict with id, resources, costs, etc.
        """
        await self._publish(
            session_id,
            "proposal",
            {"proposal": proposal},
        )

    async def publish_session_title_update(
        self,
        session_id: str,
        title: str,
    ) -> None:
        """Publish session title update to connected clients.

        Args:
            session_id: Chat session ID
            title: New session title
        """
        await self._publish(
            session_id,
            "session_title_update",
            {"session_id": session_id, "title": title},
        )

    # =========================================================================
    # GitOps / PR Events (Context Lake migration)
    # =========================================================================

    async def publish_pr_created(
        self,
        session_id: str,
        pull_request_url: str,
        pull_request_number: int,
    ) -> None:
        """Notify chat clients that a PR was created."""
        await self._publish(
            session_id,
            "pr_created",
            {
                "pull_request_url": pull_request_url,
                "pull_request_number": pull_request_number,
            },
        )

    async def publish_pr_merged(
        self,
        session_id: str,
        deployment_url: str | None = None,
    ) -> None:
        """Notify chat clients that PR was merged and deployment started."""
        await self._publish(
            session_id,
            "pr_merged",
            {
                "deployment_url": deployment_url,
            },
        )

    async def publish_deployment_success(
        self,
        session_id: str,
        outputs: dict[str, str],
        next_steps: list[str],
    ) -> None:
        """Publish deployment success with live outputs.

        Args:
            session_id: Chat session ID
            outputs: Terraform outputs (URLs, IPs, etc.)
            next_steps: Guidance for user on what to do next
        """
        await self._publish(
            session_id,
            "deployment_success",
            {
                "outputs": outputs,
                "next_steps": next_steps,
            },
        )

    async def publish_credential_request(
        self,
        session_id: str,
        provider: str,
        required_fields: list[str],
    ) -> None:
        """Request credentials from user in chat.

        Args:
            session_id: Chat session ID
            provider: Cloud provider needing credentials
            required_fields: List of required credential fields
        """
        await self._publish(
            session_id,
            "credential_request",
            {
                "provider": provider,
                "required_fields": required_fields,
                "message": f"I need your {provider} credentials to proceed. Would you like to provide them?",
            },
        )

    async def publish_terraform_generated(
        self,
        session_id: str,
        terraform_files: dict[str, str],
        estimated_cost: float,
        resources: list[str],
        warnings: list[str] | None = None,
    ) -> None:
        """Publish generated Terraform for plan approval (Context Lake v2).

        This replaces publish_intent_generated() in the new architecture.
        Sends the actual Terraform files for the frontend to render.

        Args:
            session_id: Chat session ID
            terraform_files: Dict of filename -> content (e.g., main.tf, variables.tf)
            estimated_cost: Estimated monthly cost in USD
            resources: List of resources that will be created
            warnings: Optional warnings from generation
        """
        await self._publish(
            session_id,
            "terraform_generated",
            {
                "terraform_files": terraform_files,
                "estimated_cost": estimated_cost,
                "resources": resources,
                "warnings": warnings or [],
            },
        )

    async def publish_preview_ready(
        self,
        session_id: str,
        resources_to_create: list[str],
        changes_summary: str,
        estimated_cost: float | None,
    ) -> None:
        """Publish terraform plan preview for PR approval.

        Args:
            session_id: Chat session ID
            resources_to_create: List of resources that will be created
            changes_summary: Summary of changes
            estimated_cost: Estimated cost if available
        """
        await self._publish(
            session_id,
            "preview_ready",
            {
                "resources_to_create": resources_to_create,
                "changes_summary": changes_summary,
                "estimated_cost": estimated_cost,
            },
        )

    # =========================================================================
    # Task Planning Events (Agent Interactive UX)
    # =========================================================================

    async def publish_task_plan(
        self,
        session_id: str,
        plan: dict[str, Any],
    ) -> None:
        """Publish task plan for user approval before execution.

        Args:
            session_id: Chat session ID
            plan: Task plan with steps, estimated duration, risks
        """
        await self._publish(
            session_id,
            "task_plan_generated",
            {"plan": plan},
        )

    async def publish_task_step_update(
        self,
        session_id: str,
        step_id: str,
        status: str,
        message: str | None = None,
    ) -> None:
        """Update status of a task plan step during execution.

        Args:
            session_id: Chat session ID
            step_id: ID of the step being updated
            status: Step status (pending, running, completed, failed)
            message: Optional status message
        """
        await self._publish(
            session_id,
            "task_step_update",
            {"step_id": step_id, "status": status, "message": message},
        )

    # =========================================================================
    # User Clarification Events (Agent Interactive UX)
    # =========================================================================

    async def publish_user_question(
        self,
        session_id: str,
        question_id: str,
        question: str,
        options: list[str] | None = None,
        allow_freeform: bool = True,
    ) -> None:
        """Request clarification from user, pausing agent execution.

        Args:
            session_id: Chat session ID
            question_id: Unique ID for the question
            question: The question to ask the user
            options: Optional list of predefined answer options
            allow_freeform: Whether to allow free-form text answers
        """
        await self._publish(
            session_id,
            "user_question_requested",
            {
                "question_id": question_id,
                "question": question,
                "options": options,
                "allow_freeform": allow_freeform,
            },
        )

    async def publish_decision_requested(
        self,
        session_id: str,
        decision_id: str,
        decision_type: str,
        title: str,
        description: str,
        options: list[dict[str, str]],
        context: dict[str, Any] | None = None,
    ) -> None:
        """Publish a structured decision request for approval gates (plan, terraform)."""
        await self._publish(
            session_id,
            "decision_requested",
            {
                "decision_id": decision_id,
                "decision_type": decision_type,
                "title": title,
                "description": description,
                "options": options,
                "context": context or {},
            },
        )

    # =========================================================================
    # Tool Approval Events (Agent Interactive UX)
    # =========================================================================

    async def publish_tool_approval_required(
        self,
        session_id: str,
        approval_id: str,
        tool_name: str,
        inputs: dict[str, Any],
        reason: str | None = None,
    ) -> None:
        """Request approval before executing a dangerous tool.

        Args:
            session_id: Chat session ID
            approval_id: Unique ID for the approval request
            tool_name: Name of the tool requiring approval
            inputs: Tool input parameters (scrubbed for display)
            reason: Why this tool requires approval
        """
        await self._publish(
            session_id,
            "tool_approval_required",
            {
                "approval_id": approval_id,
                "tool_name": tool_name,
                "inputs": inputs,
                "reason": reason,
            },
        )

    # =========================================================================
    # Generative UI Events
    # =========================================================================

    async def publish_render_component(
        self,
        session_id: str,
        component_id: str,
        props: dict[str, Any],
        placement: str = "inline",
    ) -> None:
        """Publish a render_component event to dynamically render UI in chat.

        The AI orchestrator calls this to inject rich UI components
        (deployment lists, cost breakdowns, infra overview, etc.) directly
        into the chat conversation.

        Args:
            session_id: Chat session ID
            component_id: Registry key identifying the React component
            props: Props to pass to the component
            placement: Where to render ("inline" in message flow, "panel" in sidebar)
        """
        await self._publish(
            session_id,
            "render_component",
            {
                "component_id": component_id,
                "props": props,
                "placement": placement,
            },
        )


# Singleton instance
chat_websocket_manager = ChatWebSocketManager()
