"""Step orchestration layer for two-phase deployment flow.

DEPRECATED: This module is no longer used by the main chat flow.
The orchestrator agent (orchestrator_agent.py) now handles step progress
by publishing task_step_update events directly from its tools.

Kept for backward compatibility. Will be removed in a future release.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.services.chat_websocket import chat_websocket_manager

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

logger = logging.getLogger(__name__)


@dataclass
class StepDefinition:
    """A single step in a phase plan."""

    id: str
    action: str
    description: str
    tool_name: str | None = None


@dataclass
class PhasePlan:
    """A plan for a deployment phase with ordered steps."""

    request_summary: str
    steps: list[StepDefinition]
    estimated_duration_minutes: int = 2
    risks: list[str] = field(default_factory=list)
    requires_user_approval: bool = False


# ---------------------------------------------------------------------------
# Predefined step templates
# ---------------------------------------------------------------------------

PLANNING_STEPS = [
    StepDefinition(
        id="plan-1",
        action="Connecting to repository",
        description="Streaming initial status to chat",
    ),
    StepDefinition(
        id="plan-2",
        action="Building Context Lake",
        description="Fetching provider schemas, repo analysis, and deployment history",
        tool_name="context_lake",
    ),
    StepDefinition(
        id="plan-3",
        action="Running PlanAgent",
        description="AI analyzes repository and generates deployment plan",
        tool_name="plan_agent",
    ),
    StepDefinition(
        id="plan-4",
        action="Validating and storing plan",
        description="Saving deployment plan and publishing results",
    ),
]

PLAN_REFINEMENT_STEPS = [
    StepDefinition(
        id="plan-1",
        action="Analyzing feedback",
        description="Processing your refinement request",
    ),
    StepDefinition(
        id="plan-2",
        action="Rebuilding Context Lake",
        description="Refreshing provider schemas and repo context",
        tool_name="context_lake",
    ),
    StepDefinition(
        id="plan-3",
        action="Re-running PlanAgent",
        description="Generating revised deployment plan with your feedback",
        tool_name="plan_agent",
    ),
    StepDefinition(
        id="plan-4",
        action="Validating and storing revised plan",
        description="Saving updated plan and publishing results",
    ),
]

TERRAFORM_GENERATION_STEPS = [
    StepDefinition(
        id="tf-1",
        action="Rebuilding Context Lake",
        description="Refreshing provider schemas for Terraform generation",
        tool_name="context_lake",
    ),
    StepDefinition(
        id="tf-2",
        action="Running TerraformAgent",
        description="AI generates infrastructure as code from approved plan",
        tool_name="terraform_agent",
    ),
    StepDefinition(
        id="tf-3",
        action="Processing Terraform output",
        description="Extracting files, costs, and resource information",
    ),
    StepDefinition(
        id="tf-4",
        action="Storing results",
        description="Saving Terraform files and publishing for review",
    ),
]

TERRAFORM_REFINEMENT_STEPS = [
    StepDefinition(
        id="tfr-1",
        action="Analyzing feedback",
        description="Processing your infrastructure refinement request",
    ),
    StepDefinition(
        id="tfr-2",
        action="Rebuilding Context Lake",
        description="Refreshing provider schemas and context",
        tool_name="context_lake",
    ),
    StepDefinition(
        id="tfr-3",
        action="Re-running TerraformAgent",
        description="Regenerating Terraform with your modifications",
        tool_name="terraform_agent",
    ),
    StepDefinition(
        id="tfr-4",
        action="Storing refined results",
        description="Saving updated Terraform files and publishing for review",
    ),
]


# ---------------------------------------------------------------------------
# Builder functions
# ---------------------------------------------------------------------------


def build_planning_phase(summary: str) -> PhasePlan:
    """Build a phase plan for initial deployment planning."""
    return PhasePlan(
        request_summary=summary,
        steps=list(PLANNING_STEPS),
        estimated_duration_minutes=2,
    )


def build_plan_refinement_phase(summary: str) -> PhasePlan:
    """Build a phase plan for plan refinement based on user feedback."""
    return PhasePlan(
        request_summary=summary,
        steps=list(PLAN_REFINEMENT_STEPS),
        estimated_duration_minutes=2,
    )


def build_terraform_phase(summary: str) -> PhasePlan:
    """Build a phase plan for Terraform generation from approved plan."""
    return PhasePlan(
        request_summary=summary,
        steps=list(TERRAFORM_GENERATION_STEPS),
        estimated_duration_minutes=3,
    )


def build_terraform_refinement_phase(summary: str) -> PhasePlan:
    """Build a phase plan for Terraform refinement based on user feedback."""
    return PhasePlan(
        request_summary=summary,
        steps=list(TERRAFORM_REFINEMENT_STEPS),
        estimated_duration_minutes=3,
    )


# ---------------------------------------------------------------------------
# StepOrchestrator
# ---------------------------------------------------------------------------


class StepOrchestrator:
    """Drives step-by-step progress updates for a deployment phase.

    Usage::

        plan = build_planning_phase("Deploy Next.js app to DigitalOcean")
        orchestrator = StepOrchestrator(session_id, plan)
        await orchestrator.publish_plan()

        async with orchestrator.step("plan-1"):
            # do work ...
        async with orchestrator.step("plan-2"):
            # do work ...
    """

    def __init__(self, session_id: str, plan: PhasePlan) -> None:
        self._session_id = session_id
        self._plan = plan

    def _plan_to_dict(self) -> dict:
        """Serialize the plan to a dict matching the frontend TaskPlan interface."""
        return {
            "request_summary": self._plan.request_summary,
            "steps": [
                {
                    "id": s.id,
                    "action": s.action,
                    "description": s.description,
                    "tool_name": s.tool_name,
                    "status": "pending",
                }
                for s in self._plan.steps
            ],
            "estimated_duration_minutes": self._plan.estimated_duration_minutes,
            "risks": self._plan.risks,
            "requires_user_approval": self._plan.requires_user_approval,
        }

    async def publish_plan(self) -> None:
        """Publish the full phase plan to the frontend via WebSocket."""
        await chat_websocket_manager.publish_task_plan(
            self._session_id,
            self._plan_to_dict(),
        )

    @asynccontextmanager
    async def step(self, step_id: str) -> AsyncIterator[None]:
        """Context manager that publishes running/completed/failed for a step.

        On enter: publishes status ``"running"``
        On successful exit: publishes status ``"completed"``
        On exception: publishes status ``"failed"`` and re-raises
        """
        await chat_websocket_manager.publish_task_step_update(
            self._session_id,
            step_id,
            "running",
        )
        try:
            yield
        except Exception:
            await chat_websocket_manager.publish_task_step_update(
                self._session_id,
                step_id,
                "failed",
            )
            raise
        else:
            await chat_websocket_manager.publish_task_step_update(
                self._session_id,
                step_id,
                "completed",
            )
