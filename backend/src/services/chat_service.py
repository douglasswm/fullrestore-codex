"""
Chat service for database operations.

Provides chat session and message persistence.
"""

import json
import logging
from typing import Any
from uuid import UUID

from src.config.database import get_db
from src.models.chat import (
    AgentMode,
    ChatMessage,
    ChatSession,
    FileContext,
    MessageRole,
    ToolExecution,
)

logger = logging.getLogger(__name__)

# SQL column lists for consistent queries
# Note: current_proposal_id removed in Context Lake migration (2026-02-05)
# Note: terraform_result, terraform_files added for Context Lake v2 (2026-02-05)
_SESSION_COLUMNS = """id, user_id, repository_id, title, created_at, updated_at,
                      selected_repository_ids, active_deployment_id,
                      agent_mode, current_intent, target_repository, plan_approved,
                      plan_approved_at, chat_flow_phase, terraform_result, terraform_files"""
_MESSAGE_COLUMNS = """id, session_id, role, content, context, tool_executions, components, created_at"""

# Constraints from implementation plan
MAX_MESSAGES_PER_SESSION = 200
MESSAGE_HISTORY_LIMIT = 10  # Only send last 10 messages to Claude


class ChatService:
    """Service for chat database operations."""

    async def create_session(
        self,
        user_id: UUID,
        repository_id: UUID,
        title: str | None = None,
    ) -> ChatSession:
        """Create a new chat session.

        Args:
            user_id: Database UUID of the user
            repository_id: Repository ID for the chat
            title: Optional session title (defaults to 'New Chat')

        Returns:
            Created ChatSession model
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                INSERT INTO chat_sessions (user_id, repository_id, title)
                VALUES ($1, $2, COALESCE($3, 'New Chat'))
                RETURNING {_SESSION_COLUMNS}
                """,
                user_id,
                repository_id,
                title,
            )
            session = self._row_to_session(row)
            logger.info(f"Created chat session: {session.id} for user {user_id}")
            return session

    async def list_sessions(
        self,
        user_id: UUID,
        page: int = 1,
        per_page: int = 20,
    ) -> tuple[list[ChatSession], int]:
        """Get paginated chat sessions for a user.

        Args:
            user_id: Database UUID of the user
            page: Page number (1-indexed)
            per_page: Items per page

        Returns:
            Tuple of (list of ChatSession models, total count)
        """
        async with get_db() as conn:
            offset = (page - 1) * per_page

            # Get total count
            total = await conn.fetchval(
                "SELECT COUNT(*) FROM chat_sessions WHERE user_id = $1",
                user_id,
            )

            # Get paginated results, ordered by most recently updated
            rows = await conn.fetch(
                f"""
                SELECT {_SESSION_COLUMNS}
                FROM chat_sessions
                WHERE user_id = $1
                ORDER BY updated_at DESC
                LIMIT $2 OFFSET $3
                """,
                user_id,
                per_page,
                offset,
            )

            sessions = [self._row_to_session(row) for row in rows]
            return sessions, total or 0

    async def get_session(
        self,
        session_id: UUID,
        user_id: UUID | None = None,
    ) -> ChatSession | None:
        """Get a chat session by ID.

        Args:
            session_id: Session UUID
            user_id: Optional user ID for ownership validation

        Returns:
            ChatSession model if found, None otherwise
        """
        async with get_db() as conn:
            if user_id:
                row = await conn.fetchrow(
                    f"""
                    SELECT {_SESSION_COLUMNS}
                    FROM chat_sessions
                    WHERE id = $1 AND user_id = $2
                    """,
                    session_id,
                    user_id,
                )
            else:
                row = await conn.fetchrow(
                    f"""
                    SELECT {_SESSION_COLUMNS}
                    FROM chat_sessions
                    WHERE id = $1
                    """,
                    session_id,
                )
            return self._row_to_session(row) if row else None

    async def update_session_title(
        self,
        session_id: UUID,
        title: str,
        user_id: UUID | None = None,
    ) -> ChatSession | None:
        """Update a chat session's title.

        Args:
            session_id: Session UUID
            title: New title
            user_id: Optional user ID for ownership validation

        Returns:
            Updated ChatSession model if found, None otherwise
        """
        async with get_db() as conn:
            if user_id:
                row = await conn.fetchrow(
                    f"""
                    UPDATE chat_sessions
                    SET title = $2, updated_at = NOW()
                    WHERE id = $1 AND user_id = $3
                    RETURNING {_SESSION_COLUMNS}
                    """,
                    session_id,
                    title,
                    user_id,
                )
            else:
                row = await conn.fetchrow(
                    f"""
                    UPDATE chat_sessions
                    SET title = $2, updated_at = NOW()
                    WHERE id = $1
                    RETURNING {_SESSION_COLUMNS}
                    """,
                    session_id,
                    title,
                )
            return self._row_to_session(row) if row else None

    async def delete_session(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete a chat session (cascade deletes messages).

        Args:
            session_id: Session UUID
            user_id: User ID for ownership validation

        Returns:
            True if deleted, False if not found
        """
        async with get_db() as conn:
            result = await conn.execute(
                """
                DELETE FROM chat_sessions
                WHERE id = $1 AND user_id = $2
                """,
                session_id,
                user_id,
            )
            deleted = result == "DELETE 1"
            if deleted:
                logger.info(f"Deleted chat session: {session_id}")
            return deleted

    async def add_message(
        self,
        session_id: UUID,
        role: MessageRole,
        content: str,
        context: list[FileContext] | None = None,
        tool_executions: list[dict[str, Any]] | None = None,
        components: list[dict[str, Any]] | None = None,
    ) -> ChatMessage:
        """Add a message to a chat session.

        Args:
            session_id: Parent session UUID
            role: Message role (user or assistant)
            content: Message content
            context: Optional file contexts used in response
            tool_executions: Optional list of tool execution records (assistant messages only)
            components: Optional Neo-style rich UI components (plan_summary, file_changes, etc.)

        Returns:
            Created ChatMessage model

        Raises:
            ValueError: If session has reached max message limit
        """
        async with get_db() as conn:
            # Use transaction with row-level lock to prevent race conditions
            async with conn.transaction():
                # Lock the session row to prevent concurrent message additions
                await conn.fetchrow(
                    "SELECT id FROM chat_sessions WHERE id = $1 FOR UPDATE",
                    session_id,
                )

                # Check message count limit (now safe from races)
                count = await conn.fetchval(
                    "SELECT COUNT(*) FROM chat_messages WHERE session_id = $1",
                    session_id,
                )
                if count >= MAX_MESSAGES_PER_SESSION:
                    raise ValueError(f"Session has reached maximum message limit ({MAX_MESSAGES_PER_SESSION})")

                # Prepare context as list of dicts - asyncpg JSONB codec handles serialization
                context_data = None
                if context:
                    context_data = [c.model_dump() for c in context]

                # Prepare tool_executions - asyncpg JSONB codec handles serialization
                tool_executions_data = tool_executions

                # Prepare components - asyncpg JSONB codec handles serialization
                components_data = components

                # Insert message
                row = await conn.fetchrow(
                    f"""
                    INSERT INTO chat_messages (session_id, role, content, context, tool_executions, components)
                    VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6::jsonb)
                    RETURNING {_MESSAGE_COLUMNS}
                    """,
                    session_id,
                    role.value,
                    content,
                    context_data,
                    tool_executions_data,
                    components_data,
                )

                # Update session's updated_at timestamp
                await conn.execute(
                    """
                    UPDATE chat_sessions
                    SET updated_at = NOW()
                    WHERE id = $1
                    """,
                    session_id,
                )

            # Parse context and tool_executions back from JSON (outside transaction)
            message_dict = dict(row)
            if message_dict.get("context"):
                # Handle both parsed (list) and string (JSON) formats
                ctx_data = message_dict["context"]
                if isinstance(ctx_data, str):
                    ctx_data = json.loads(ctx_data)
                message_dict["context"] = [FileContext.model_validate(c) for c in ctx_data]
            if message_dict.get("tool_executions"):
                # Handle both parsed (list) and string (JSON) formats
                tool_data = message_dict["tool_executions"]
                if isinstance(tool_data, str):
                    tool_data = json.loads(tool_data)
                message_dict["tool_executions"] = [ToolExecution.model_validate(t) for t in tool_data]
            if message_dict.get("components"):
                # Handle both parsed (list) and string (JSON) formats
                comp_data = message_dict["components"]
                if isinstance(comp_data, str):
                    comp_data = json.loads(comp_data)
                message_dict["components"] = comp_data  # Keep as list of dicts

            return ChatMessage.model_validate(message_dict)

    async def get_messages(
        self,
        session_id: UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ChatMessage]:
        """Get messages for a chat session.

        Args:
            session_id: Session UUID
            limit: Maximum number of messages to return
            offset: Pagination offset

        Returns:
            List of ChatMessage models
        """
        async with get_db() as conn:
            rows = await conn.fetch(
                f"""
                SELECT {_MESSAGE_COLUMNS}
                FROM chat_messages
                WHERE session_id = $1
                ORDER BY created_at ASC
                LIMIT $2 OFFSET $3
                """,
                session_id,
                limit,
                offset,
            )

            messages = []
            for row in rows:
                message_dict = dict(row)
                if message_dict.get("context"):
                    # Handle both parsed (list) and string (JSON) formats
                    ctx_data = message_dict["context"]
                    if isinstance(ctx_data, str):
                        ctx_data = json.loads(ctx_data)
                    message_dict["context"] = [FileContext.model_validate(c) for c in ctx_data]
                if message_dict.get("tool_executions"):
                    # Handle both parsed (list) and string (JSON) formats
                    tool_data = message_dict["tool_executions"]
                    if isinstance(tool_data, str):
                        tool_data = json.loads(tool_data)
                    message_dict["tool_executions"] = [ToolExecution.model_validate(t) for t in tool_data]
                if message_dict.get("components"):
                    # Handle both parsed (list) and string (JSON) formats
                    comp_data = message_dict["components"]
                    if isinstance(comp_data, str):
                        comp_data = json.loads(comp_data)
                    message_dict["components"] = comp_data  # Keep as list of dicts
                messages.append(ChatMessage.model_validate(message_dict))

            return messages

    async def get_recent_messages_for_context(
        self,
        session_id: UUID,
    ) -> list[dict[str, str]]:
        """Get recent messages formatted for Claude API context.

        Only returns the last MESSAGE_HISTORY_LIMIT messages to fit within
        Claude's context window.

        Args:
            session_id: Session UUID

        Returns:
            List of message dicts with 'role' and 'content' keys
        """
        async with get_db() as conn:
            rows = await conn.fetch(
                """
                SELECT role, content
                FROM chat_messages
                WHERE session_id = $1
                ORDER BY created_at DESC
                LIMIT $2
                """,
                session_id,
                MESSAGE_HISTORY_LIMIT,
            )

            # Reverse to get chronological order
            return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    async def count_messages(self, session_id: UUID) -> int:
        """Count messages in a session.

        Args:
            session_id: Session UUID

        Returns:
            Message count
        """
        async with get_db() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM chat_messages WHERE session_id = $1",
                session_id,
            )
            return count or 0

    # =========================================================================
    # Deployment Mode Operations
    # =========================================================================

    async def set_agent_mode(
        self,
        session_id: UUID,
        agent_mode: AgentMode,
        user_id: UUID | None = None,
    ) -> ChatSession | None:
        """Set the SDK agent mode for a session.

        Args:
            session_id: Session UUID
            agent_mode: New agent mode (PLAN or APPLY)
            user_id: Optional user ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        return await self._update_session_field(session_id, "agent_mode", agent_mode.value, user_id)

    async def set_selected_repositories(
        self,
        session_id: UUID,
        repository_ids: list[UUID],
        user_id: UUID | None = None,
    ) -> ChatSession | None:
        """Set selected repositories for deployment.

        Args:
            session_id: Session UUID
            repository_ids: List of repository UUIDs
            user_id: Optional user ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        async with get_db() as conn:
            repo_ids_str = [str(rid) for rid in repository_ids]
            if user_id:
                row = await conn.fetchrow(
                    f"""
                    UPDATE chat_sessions
                    SET selected_repository_ids = $2,
                        updated_at = NOW()
                    WHERE id = $1 AND user_id = $3
                    RETURNING {_SESSION_COLUMNS}
                    """,
                    session_id,
                    repo_ids_str,
                    user_id,
                )
            else:
                row = await conn.fetchrow(
                    f"""
                    UPDATE chat_sessions
                    SET selected_repository_ids = $2,
                        updated_at = NOW()
                    WHERE id = $1
                    RETURNING {_SESSION_COLUMNS}
                    """,
                    session_id,
                    repo_ids_str,
                )
            return self._row_to_session(row) if row else None

    # NOTE: set_current_proposal removed in Context Lake migration (2026-02-05)
    # Proposals are deprecated; use current_intent for GitOps workflow instead.

    async def set_active_deployment(
        self,
        session_id: UUID,
        deployment_id: UUID | None,
        user_id: UUID | None = None,
    ) -> ChatSession | None:
        """Set the active deployment for a session.

        Args:
            session_id: Session UUID
            deployment_id: Deployment UUID or None to clear
            user_id: Optional user ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        return await self._update_session_field(session_id, "active_deployment_id", deployment_id, user_id)

    async def _update_session_field(
        self,
        session_id: UUID,
        field: str,
        value: str | UUID | None,
        user_id: UUID | None = None,
    ) -> ChatSession | None:
        """Update a single field on a chat session.

        Args:
            session_id: Session UUID
            field: Field name to update (must be a valid column name)
            value: New value
            user_id: Optional user ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        async with get_db() as conn:
            if user_id:
                row = await conn.fetchrow(
                    f"""
                    UPDATE chat_sessions
                    SET {field} = $2, updated_at = NOW()
                    WHERE id = $1 AND user_id = $3
                    RETURNING {_SESSION_COLUMNS}
                    """,
                    session_id,
                    value,
                    user_id,
                )
            else:
                row = await conn.fetchrow(
                    f"""
                    UPDATE chat_sessions
                    SET {field} = $2, updated_at = NOW()
                    WHERE id = $1
                    RETURNING {_SESSION_COLUMNS}
                    """,
                    session_id,
                    value,
                )
            return self._row_to_session(row) if row else None

    def _row_to_session(self, row) -> ChatSession:
        """Convert database row to ChatSession model."""
        data = dict(row)

        # Parse agent_mode (PLAN/APPLY, with backwards compat for ADVISOR/COMMANDER)
        agent_mode_str = data.get("agent_mode", "PLAN")
        # Handle legacy values
        if agent_mode_str == "ADVISOR":
            agent_mode_str = "PLAN"
        elif agent_mode_str == "COMMANDER":
            agent_mode_str = "APPLY"
        agent_mode = AgentMode(agent_mode_str) if agent_mode_str else AgentMode.PLAN

        # Parse repository IDs from string array
        selected_ids = []
        if data.get("selected_repository_ids"):
            selected_ids = [UUID(rid) for rid in data["selected_repository_ids"]]

        # Handle current_intent - may be string if double-encoded in DB
        current_intent = data.get("current_intent")
        if isinstance(current_intent, str):
            current_intent = json.loads(current_intent)

        # Handle terraform_result - Context Lake v2 field
        terraform_result = data.get("terraform_result")
        if isinstance(terraform_result, str):
            try:
                terraform_result = json.loads(terraform_result)
            except json.JSONDecodeError:
                logger.warning("Failed to parse terraform_result for session %s", data["id"])
                terraform_result = None

        # Handle terraform_files - Context Lake v2 field
        terraform_files = data.get("terraform_files")
        if isinstance(terraform_files, str):
            try:
                terraform_files = json.loads(terraform_files)
            except json.JSONDecodeError:
                logger.warning("Failed to parse terraform_files for session %s", data["id"])
                terraform_files = None

        return ChatSession(
            id=data["id"],
            user_id=data["user_id"],
            repository_id=data.get("repository_id"),
            title=data.get("title", "New Chat"),
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            selected_repository_ids=selected_ids,
            active_deployment_id=data.get("active_deployment_id"),
            agent_mode=agent_mode,
            current_intent=current_intent,
            target_repository=data.get("target_repository"),
            plan_approved=data.get("plan_approved", False),
            plan_approved_at=data.get("plan_approved_at"),
            chat_flow_phase=data.get("chat_flow_phase"),
            terraform_result=terraform_result,
            terraform_files=terraform_files,
        )

    # =========================================================================
    # Neo Two-Phase Flow Operations
    # =========================================================================

    async def set_chat_flow_phase(
        self,
        session_id: UUID,
        phase: str | None,
        user_id: UUID,
    ) -> ChatSession | None:
        """Set the deployment flow phase for a session.

        Args:
            session_id: Session UUID
            phase: Flow phase (None, "plan_generated", "terraform_generated")
            user_id: User ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        return await self._update_session_field(session_id, "chat_flow_phase", phase, user_id)

    async def set_deployment_plan(
        self,
        session_id: UUID,
        plan_dict: dict | None,
        user_id: UUID,
    ) -> ChatSession | None:
        """Store a DeploymentPlan in current_intent and set phase to plan_generated.

        Args:
            session_id: Session UUID
            plan_dict: DeploymentPlan as dict (or None to clear)
            user_id: User ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                UPDATE chat_sessions
                SET current_intent = $1::jsonb,
                    chat_flow_phase = 'plan_generated',
                    plan_approved = FALSE,
                    plan_approved_at = NULL,
                    terraform_result = NULL,
                    terraform_files = NULL,
                    updated_at = NOW()
                WHERE id = $2 AND user_id = $3
                RETURNING {_SESSION_COLUMNS}
                """,
                plan_dict,
                session_id,
                user_id,
            )
            return self._row_to_session(row) if row else None

    # =========================================================================
    # Context Lake / GitOps Intent Operations
    # =========================================================================

    async def set_current_intent(
        self,
        session_id: UUID,
        intent: dict | None,
        target_repository: str | None,
        user_id: UUID,
    ) -> ChatSession | None:
        """Store the generated deployment intent for a session.

        Args:
            session_id: Session UUID
            intent: DeploymentIntent as dict (or None to clear)
            target_repository: GitOps target repo (owner/repo)
            user_id: User ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        async with get_db() as conn:
            # Pass dict directly - asyncpg JSONB codec handles serialization
            row = await conn.fetchrow(
                f"""
                UPDATE chat_sessions
                SET current_intent = $1::jsonb,
                    target_repository = $2,
                    plan_approved = FALSE,
                    plan_approved_at = NULL,
                    updated_at = NOW()
                WHERE id = $3 AND user_id = $4
                RETURNING {_SESSION_COLUMNS}
                """,
                intent,
                target_repository,
                session_id,
                user_id,
            )
            return self._row_to_session(row) if row else None

    async def set_terraform_result(
        self,
        session_id: UUID,
        result: dict | None,
        terraform_files: dict | None,
        target_repository: str | None,
        user_id: UUID,
    ) -> ChatSession | None:
        """Store grounded Terraform generation result for a session.

        This is the Context Lake v2 method that replaces set_current_intent()
        for the single-pass architecture. The result contains metadata from
        TerraformAgent (reasoning, cost, resources, warnings) and the
        terraform_files contain the actual HCL code.

        Args:
            session_id: Session UUID
            result: TerraformGenerationResult metadata as dict (or None to clear)
            terraform_files: Generated Terraform files dict (main_tf, variables_tf, etc.)
            target_repository: GitOps target repo (owner/repo)
            user_id: User ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        async with get_db() as conn:
            # Pass dicts directly - asyncpg JSONB codec handles serialization
            row = await conn.fetchrow(
                f"""
                UPDATE chat_sessions
                SET terraform_result = $1::jsonb,
                    terraform_files = $2::jsonb,
                    target_repository = $3,
                    plan_approved = FALSE,
                    plan_approved_at = NULL,
                    updated_at = NOW()
                WHERE id = $4 AND user_id = $5
                RETURNING {_SESSION_COLUMNS}
                """,
                result,
                terraform_files,
                target_repository,
                session_id,
                user_id,
            )
            return self._row_to_session(row) if row else None

    async def set_plan_approved(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> ChatSession | None:
        """Mark the current plan as approved.

        Args:
            session_id: Session UUID
            user_id: User ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                UPDATE chat_sessions
                SET plan_approved = TRUE,
                    plan_approved_at = NOW(),
                    updated_at = NOW()
                WHERE id = $1 AND user_id = $2
                RETURNING {_SESSION_COLUMNS}
                """,
                session_id,
                user_id,
            )
            return self._row_to_session(row) if row else None

    async def mark_plan_approved_if_unset(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> ChatSession | None:
        """Atomically mark the current plan as approved if not already approved.

        This guards against duplicate approval/deploy requests racing in parallel.

        Args:
            session_id: Session UUID
            user_id: User ID for ownership validation

        Returns:
            Updated ChatSession when the flag was claimed, None otherwise.
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                UPDATE chat_sessions
                SET plan_approved = TRUE,
                    plan_approved_at = NOW(),
                    updated_at = NOW()
                WHERE id = $1
                  AND user_id = $2
                  AND plan_approved = FALSE
                RETURNING {_SESSION_COLUMNS}
                """,
                session_id,
                user_id,
            )
            return self._row_to_session(row) if row else None

    async def clear_plan_approval(
        self,
        session_id: UUID,
        user_id: UUID,
    ) -> ChatSession | None:
        """Clear plan approval (e.g., when regenerating).

        Args:
            session_id: Session UUID
            user_id: User ID for ownership validation

        Returns:
            Updated ChatSession or None if not found
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                f"""
                UPDATE chat_sessions
                SET plan_approved = FALSE,
                    plan_approved_at = NULL,
                    updated_at = NOW()
                WHERE id = $1 AND user_id = $2
                RETURNING {_SESSION_COLUMNS}
                """,
                session_id,
                user_id,
            )
            return self._row_to_session(row) if row else None


# Singleton instance
chat_service = ChatService()
