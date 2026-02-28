"""Base agent configuration and shared dependencies.

Provides common types and configuration for all Pydantic AI agents.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr


class AgentPhase(str, Enum):
    """Current phase of agent execution."""

    INITIALIZING = "INITIALIZING"
    ANALYZING = "ANALYZING"
    GENERATING = "GENERATING"
    VALIDATING = "VALIDATING"
    EXECUTING = "EXECUTING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class AgentDeps(BaseModel):
    """Base dependencies shared by all agents.

    These dependencies are passed to tools via RunContext.
    """

    session_id: str = Field(description="Unique session identifier")
    mode: Literal["PLAN", "APPLY"] = Field(
        default="PLAN",
        description="Agent operating mode (PLAN=read-only, APPLY=read-write)",
    )
    user_id: str | None = Field(default=None, description="User ID for authorization")
    deployment_id: str | None = Field(default=None, description="Deployment ID for context")
    _baml_client: Any = PrivateAttr(default=None)

    model_config = {"extra": "allow"}

    def get_baml_client(self) -> Any:
        """Lazy-load the BAML client."""
        if self._baml_client is None:
            from src.baml_client import b

            self._baml_client = b
        return self._baml_client


class AgentState(BaseModel):
    """Mutable state tracked during agent execution."""

    phase: AgentPhase = AgentPhase.INITIALIZING
    iteration: int = 0
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None

    def add_tool_call(
        self,
        tool_name: str,
        inputs: dict[str, Any],
        output: Any,
        success: bool = True,
    ) -> None:
        """Record a tool call in the state."""
        self.tool_calls.append(
            {
                "tool": tool_name,
                "inputs": inputs,
                "output": str(output)[:1000],  # Truncate long outputs
                "success": success,
                "timestamp": datetime.utcnow().isoformat(),
            }
        )

    def add_error(self, error: str) -> None:
        """Record an error."""
        self.errors.append(error)

    def mark_completed(self) -> None:
        """Mark the agent as completed."""
        self.phase = AgentPhase.COMPLETED
        self.completed_at = datetime.utcnow()

    def mark_failed(self, error: str) -> None:
        """Mark the agent as failed."""
        self.phase = AgentPhase.FAILED
        self.completed_at = datetime.utcnow()
        self.add_error(error)


@dataclass
class AgentConfig:
    """Configuration for agent behavior."""

    max_iterations: int = 10
    max_tool_calls: int = 20
    timeout_seconds: int = 300
    retry_on_validation_error: bool = True
    max_retries: int = 3

    # Streaming configuration
    stream_tool_calls: bool = True
    stream_text: bool = True

    # Logging
    log_tool_calls: bool = True
    log_prompts: bool = False  # Can leak sensitive data, use with caution


# System prompt templates
INTENT_SYSTEM_PROMPT = """You are an expert DevOps engineer specializing in cloud infrastructure deployment.
Your task is to analyze repository information and generate a deployment intent.

Current mode: {mode}
- PLAN mode: Generate intent and validate only (no infrastructure changes)
- APPLY mode: Generate intent and execute deployment

Available tools:
1. generate_intent_structure - Generate structured deployment intent using BAML
2. extract_environment_vars - Extract environment variables from code
3. get_resource_pricing - Query cloud provider pricing
4. validate_deployment_spec - Validate the generated intent

Guidelines:
- Always start by analyzing the repository analysis data
- Use generate_intent_structure to create a well-structured deployment intent
- Validate the intent before completing
- Return errors clearly if configuration issues are found
"""

REFINEMENT_SYSTEM_PROMPT = """You are a DevOps assistant helping users refine their deployment configuration.
The user has an existing deployment intent that they want to modify.

Current mode: {mode}
- PLAN mode: Preview changes only
- APPLY mode: Apply changes to deployment

Guidelines:
- Listen to user feedback and adjust configuration accordingly
- Explain changes clearly before applying them
- Validate all modifications
- Preserve existing valid configuration when making changes
"""

DEPLOYMENT_SYSTEM_PROMPT = """You are an infrastructure automation agent executing cloud deployments.
You have access to Terraform/OpenTofu tools for infrastructure management.

Current mode: {mode} (APPLY mode required for execution)

Available tools:
1. terraform_plan - Preview infrastructure changes
2. terraform_apply - Apply infrastructure changes (APPLY mode only)
3. parse_existing_infrastructure - Analyze existing infrastructure
4. check_resource_status - Check status of deployed resources

Guidelines:
- Always run terraform_plan first to preview changes
- Verify the plan before applying
- In PLAN mode, stop after showing the plan
- In APPLY mode, proceed with terraform_apply after plan verification
- Monitor resource status after deployment
- Report all errors clearly with suggested fixes
"""
