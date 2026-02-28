"""
Chat Pydantic models for deployment-focused chat features.
"""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.models.agent_session import AgentMode  # Re-exported for use by chat_service


class MessageRole(str, Enum):
    """Message role enumeration."""

    USER = "user"
    ASSISTANT = "assistant"


class FileContext(BaseModel):
    """File context included in chat responses."""

    file_path: str = Field(..., description="Path to the file in the repository")
    content: str = Field(..., description="Truncated file content")
    start_line: int | None = Field(default=None, description="Starting line number")
    end_line: int | None = Field(default=None, description="Ending line number")


class ChatMessageBase(BaseModel):
    """Base chat message model."""

    role: MessageRole = Field(..., description="Message role (user or assistant)")
    content: str = Field(..., min_length=1, max_length=50000, description="Message content")


class ChatMessageCreate(ChatMessageBase):
    """Model for creating a new chat message."""

    pass


class ToolExecution(BaseModel):
    """Tool execution record for a chat message."""

    id: str = Field(..., description="Unique tool execution ID")
    tool_name: str = Field(..., description="Name of the tool executed")
    inputs: dict[str, Any] | None = Field(default=None, description="Tool input parameters")
    output: str | dict[str, Any] | None = Field(default=None, description="Tool output/result")
    status: str = Field(default="success", description="Execution status (running, success, error)")
    error_message: str | None = Field(default=None, description="Error message if failed")
    started_at: str | None = Field(default=None, description="Execution start timestamp")
    completed_at: str | None = Field(default=None, description="Execution end timestamp")


class ChatMessage(ChatMessageBase):
    """Full chat message model with all fields."""

    id: UUID = Field(..., description="Unique message identifier")
    session_id: UUID = Field(..., description="Parent session ID")
    context: list[FileContext] | None = Field(default=None, description="File contexts used in response")
    tool_executions: list[ToolExecution] | None = Field(
        default=None, description="Tool executions for this message (assistant messages only)"
    )
    # Neo-style rich components (plan summary, file changes, PR card, etc.)
    components: list[dict[str, Any]] | None = Field(
        default=None,
        description="Rich UI components persisted in chat (plan_summary, file_changes, resource_preview, approval_gate, pr_created)",
    )
    created_at: datetime = Field(..., description="Message timestamp")

    model_config = {"from_attributes": True}


class ChatSessionBase(BaseModel):
    """Base chat session model."""

    repository_id: UUID = Field(..., description="Repository ID for this chat")
    title: str | None = Field(default=None, max_length=200, description="Session title")


class ChatSessionCreate(ChatSessionBase):
    """Model for creating a new chat session."""

    pass


class ChatSessionUpdate(BaseModel):
    """Model for updating chat session fields."""

    title: str | None = Field(default=None, max_length=200, description="Session title")
    selected_repository_ids: list[UUID] | None = Field(default=None, description="Selected repositories for deployment")
    active_deployment_id: UUID | None = Field(default=None, description="Active deployment ID")


class ChatSession(BaseModel):
    """Full chat session model with all fields."""

    id: UUID = Field(..., description="Unique session identifier")
    user_id: UUID = Field(..., description="Owner user ID")
    repository_id: UUID | None = Field(default=None, description="Associated repository ID")
    title: str = Field(..., description="Session title")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    # Deployment mode fields
    selected_repository_ids: list[UUID] = Field(
        default_factory=list, description="Selected repositories for deployment"
    )
    active_deployment_id: UUID | None = Field(default=None, description="Active deployment ID if deploying")

    # SDK Agent mode
    agent_mode: AgentMode = Field(
        default=AgentMode.PLAN, description="SDK Agent mode (PLAN=plan only, APPLY=can apply)"
    )

    # Context Lake / GitOps fields (Neo-inspired migration)
    current_intent: dict | None = Field(default=None, description="DEPRECATED: Use terraform_result instead")
    target_repository: str | None = Field(
        default=None, description="GitOps target repo (owner/repo) for Terraform files"
    )
    plan_approved: bool = Field(default=False, description="Whether the deployment plan has been approved")
    plan_approved_at: datetime | None = Field(default=None, description="When the plan was approved")

    # Neo two-phase flow tracking
    chat_flow_phase: str | None = Field(
        default=None, description="Current deployment flow phase: None, 'plan_generated', or 'terraform_generated'"
    )

    # Context Lake v2: Grounded Terraform generation
    terraform_result: dict | None = Field(
        default=None, description="TerraformGenerationResult metadata (reasoning, cost, resources, warnings)"
    )
    terraform_files: dict | None = Field(
        default=None, description="Generated Terraform files: {main_tf, variables_tf, outputs_tf, provider_tf}"
    )

    model_config = {"from_attributes": True}


class ChatSessionWithMessages(ChatSession):
    """Chat session with messages included."""

    messages: list[ChatMessage] = Field(default_factory=list, description="Messages in this session")
    message_count: int = Field(default=0, description="Total message count")


class ChatSessionList(BaseModel):
    """Paginated list of chat sessions."""

    sessions: list[ChatSession]
    total: int = Field(..., description="Total number of sessions")
    page: int = Field(default=1, ge=1)
    per_page: int = Field(default=20, ge=1, le=100)


# Request/Response models for API endpoints
class SendMessageRequest(BaseModel):
    """Request model for sending a message."""

    content: str = Field(..., min_length=1, max_length=10000, description="Message content")


class SendMessageResponse(BaseModel):
    """Response model after sending a message."""

    message_id: UUID = Field(..., description="ID of the created user message")
    session_id: UUID = Field(..., description="Session ID")
    status: str = Field(default="processing", description="Message processing status")


class GenerateTitleResponse(BaseModel):
    """Response with generated session title."""

    title: str = Field(..., description="Generated session title")
