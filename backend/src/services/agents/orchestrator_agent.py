"""Agentic orchestrator for the chat deployment flow.

Replaces the hard-coded state machine in chat.py with a Pydantic AI agent
that receives each user message + context and decides what to do:
- Converse naturally (greetings, questions, clarifications)
- Build Context Lake (analyze repository)
- Generate deployment plan (Phase 1)
- Generate Terraform (Phase 2, only after plan approval)
- Ask clarifying questions

The two approval gates (plan, terraform/PR) are preserved per Constitution.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import PartDeltaEvent, TextPartDelta

from src.services.agents.base import AgentConfig
from src.services.chat_service import chat_service
from src.services.chat_websocket import chat_websocket_manager

if TYPE_CHECKING:
    from collections.abc import AsyncIterable
    from uuid import UUID

    from pydantic_ai.messages import AgentStreamEvent

    from src.models.chat import ChatSession
    from src.models.deployment_plan import DeploymentPlan
    from src.services.context_lake import ContextLakeResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------


@dataclass
class OrchestratorDeps:
    """Dependencies injected into every orchestrator tool call."""

    session_id: UUID
    user_uuid: UUID
    repository_id: UUID
    access_token: str
    repo_full_name: str
    default_branch: str
    message_history: list[dict[str, str]]
    session: ChatSession

    # Mutable state set by tools during execution
    _context: ContextLakeResult | None = field(default=None, repr=False)
    _pending_components: list[dict] = field(default_factory=list, repr=False)


# ---------------------------------------------------------------------------
# System prompt builder
# ---------------------------------------------------------------------------


def _build_orchestrator_prompt(deps: OrchestratorDeps) -> str:
    """Build a dynamic system prompt that includes session state."""
    session = deps.session
    phase = session.chat_flow_phase or "none"
    has_plan = session.current_intent is not None
    has_terraform = session.terraform_result is not None

    return f"""You are a senior DevOps deployment assistant for FullRestore.

## Capabilities
- Converse: answer questions about deployment, pricing, architecture
- Build context: analyze the user's repository via Context Lake
- Generate plan: create a deployment plan with assumptions, risks, costs
- Generate terraform: create infrastructure-as-code (ONLY after plan approval)
- Ask questions: request clarification before proceeding
- Request decisions: present structured options for user approval (plan approval, terraform approval)
- Render UI: show rich interactive components (deployment lists, cost breakdowns, infra overviews)

## Rules
- If the user's message is a greeting or general question, respond conversationally. Do NOT call any tools.
- If the user asks to deploy/host/set up infrastructure, call build_context_lake() then generate_deployment_plan(), then call request_user_decision() with decision_type="plan_approval" presenting the plan summary, assumptions, risks, cost, and options: "Approve & Generate Terraform" and "Modify Plan".
- NEVER call generate_terraform() without an approved plan (phase must be "plan_generated").
- After generating a plan, ALWAYS call request_user_decision() to let the user decide. Do NOT include action buttons, CTAs, or "next steps" instructions in your text response.
- When you see "[PLAN_APPROVED]", call build_context_lake() then generate_terraform().
- If the user gives feedback on an existing plan (phase is "plan_generated"), regenerate the plan incorporating their feedback.
- If the user gives feedback on existing terraform (phase is "terraform_generated"), regenerate terraform incorporating their feedback.
- Always call build_context_lake() before generate_deployment_plan() or generate_terraform().
- If the user's request is unclear or you need more information, call ask_clarifying_question().
- When the user asks to see deployments, infrastructure, costs, or repos, use render_component() to show rich UI.
  Available components: "deployment-list", "deployment-detail", "infra-overview", "cost-breakdown", "repo-list", "provider-status", "drift-alert"

## Session State
Phase: {phase}
Has Plan: {has_plan}
Has Terraform: {has_terraform}
Repository: {deps.repo_full_name}
"""


def _resolve_terraform_generation_constraints(
    session: ChatSession,
    user_requirements: str,
) -> tuple[str, list[str], list[str]]:
    """Resolve effective terraform requirements and hard resource constraints.

    This keeps Phase 2 generation aligned with the approved plan, especially
    when the approval trigger message is synthetic (e.g., [PLAN_APPROVED]).
    """
    plan = session.current_intent if isinstance(session.current_intent, dict) else {}
    plan_requirements = str(plan.get("user_requirements") or "").strip()
    incoming_requirements = (user_requirements or "").strip()

    if not incoming_requirements or incoming_requirements == "[PLAN_APPROVED]":
        effective_requirements = plan_requirements or "Generate Terraform for the approved deployment plan."
    elif plan_requirements and incoming_requirements != plan_requirements:
        effective_requirements = f"{plan_requirements}\n\nAdditional guidance:\n{incoming_requirements}"
    else:
        effective_requirements = incoming_requirements or plan_requirements

    resources_planned_raw = plan.get("resources_planned")
    resources_planned = (
        [str(resource) for resource in resources_planned_raw if isinstance(resource, str)]
        if isinstance(resources_planned_raw, list)
        else []
    )
    planned_types = {resource.split(".")[0] for resource in resources_planned if resource}

    required_resource_types: list[str] = []
    forbidden_resource_types: list[str] = []

    if "digitalocean_app" in planned_types and "digitalocean_droplet" not in planned_types:
        required_resource_types.append("digitalocean_app")
        forbidden_resource_types.append("digitalocean_droplet")
    elif "digitalocean_droplet" in planned_types and "digitalocean_app" not in planned_types:
        required_resource_types.append("digitalocean_droplet")
        forbidden_resource_types.append("digitalocean_app")

    return effective_requirements, required_resource_types, forbidden_resource_types


# ---------------------------------------------------------------------------
# Agent & tools
# ---------------------------------------------------------------------------


def create_orchestrator_agent(
    model: Any,
    config: AgentConfig | None = None,
) -> Agent[OrchestratorDeps, str]:
    """Create the orchestrator agent with tools."""
    config = config or AgentConfig()

    agent: Agent[OrchestratorDeps, str] = Agent(
        model,
        output_type=str,
        retries=config.max_retries,
    )

    # Register tools
    agent.tool(build_context_lake)
    agent.tool(generate_deployment_plan)
    agent.tool(generate_terraform)
    agent.tool(ask_clarifying_question)
    agent.tool(request_user_decision)
    agent.tool(render_component)

    return agent


async def build_context_lake(
    ctx: RunContext[OrchestratorDeps],
    provider: str = "digitalocean",
) -> str:
    """Analyze the user's repository and build grounding context.

    Call this before generate_deployment_plan or generate_terraform.

    Args:
        ctx: Run context with deps.
        provider: Cloud provider to target (default: digitalocean).

    Returns:
        Summary of repository analysis.
    """
    from src.services.analysis_service import analysis_service

    deps = ctx.deps
    sid = str(deps.session_id)

    await chat_websocket_manager.publish_tool_execution(
        sid, "build_context_lake", "running",
        inputs={"provider": provider, "repo": deps.repo_full_name},
    )

    try:
        # Reuse the shared _build_context_lake helper
        from src.api.chat import _build_context_lake as _do_build_context

        context = await _do_build_context(
            analysis_service=analysis_service,
            repo_full_name=deps.repo_full_name,
            default_branch=deps.default_branch,
            access_token=deps.access_token,
            user_uuid=deps.user_uuid,
            provider=provider,
        )
        deps._context = context

        services = [s.get("name", "unknown") for s in context.detected_services]
        summary = (
            f"Context Lake built for {deps.repo_full_name} on {provider}. "
            f"Detected services: {', '.join(services) or 'single service'}. "
            f"Provider version: {context.provider_version}."
        )

        await chat_websocket_manager.publish_tool_execution(
            sid, "build_context_lake", "success", output=summary,
        )

        return summary
    except Exception as exc:
        await chat_websocket_manager.publish_tool_execution(
            sid, "build_context_lake", "error", error=str(exc),
        )
        raise


async def generate_deployment_plan(
    ctx: RunContext[OrchestratorDeps],
    user_requirements: str,
) -> str:
    """Generate a deployment plan from the repository analysis.

    Must call build_context_lake() first. The plan will be shown to the user
    for approval before Terraform generation.

    Args:
        ctx: Run context with deps.
        user_requirements: What the user wants to deploy and any constraints.

    Returns:
        Summary of the generated plan.
    """
    from src.services.agents.plan_agent import run_plan_agent
    from src.services.agents.terraform_agent import TerraformAgentDeps

    deps = ctx.deps
    sid = str(deps.session_id)

    if deps._context is None:
        return "Error: build_context_lake() must be called first."

    await chat_websocket_manager.publish_tool_execution(
        sid, "generate_deployment_plan", "running",
        inputs={"user_requirements": user_requirements},
    )
    await chat_websocket_manager.publish_deployment_phase(sid, "planning")

    try:
        agent_deps = TerraformAgentDeps(
            context=deps._context,
            model_choice="sonnet",
            scaling_tier="starter",
            user_requirements=user_requirements,
            mode="PLAN",
        )

        plan: DeploymentPlan = await run_plan_agent(agent_deps)

        # Store plan in session
        await chat_service.set_deployment_plan(
            session_id=deps.session_id,
            plan_dict=plan.model_dump(),
            user_id=deps.user_uuid,
        )

        # Update in-memory session to reflect DB state
        deps.session = deps.session.model_copy(
            update={
                "chat_flow_phase": "plan_generated",
                "current_intent": plan.model_dump(),
            }
        )

        # Build rich components
        from src.api.chat import _build_plan_components

        components = _build_plan_components(plan)
        deps._pending_components.extend(components)

        summary = (
            f"Deployment plan generated for {plan.provider} in {plan.region}. "
            f"Project type: {plan.project_type}. "
            f"Resources: {', '.join(plan.resources_planned)}. "
            f"Estimated cost: ${plan.estimated_monthly_cost:.2f}/mo. "
            f"Assumptions: {len(plan.assumptions)}. Risks: {len(plan.risks)}."
        )

        await chat_websocket_manager.publish_deployment_phase(sid, "validating")
        await chat_websocket_manager.publish_tool_execution(
            sid, "generate_deployment_plan", "success", output=summary,
        )

        return summary
    except Exception as exc:
        await chat_websocket_manager.publish_tool_execution(
            sid, "generate_deployment_plan", "error", error=str(exc),
        )
        raise


async def generate_terraform(
    ctx: RunContext[OrchestratorDeps],
    user_requirements: str,
) -> str:
    """Generate Terraform/OpenTofu configuration from an approved plan.

    Must call build_context_lake() first. Only allowed when the session
    phase is "plan_generated" (i.e., a plan has been approved).

    Args:
        ctx: Run context with deps.
        user_requirements: The deployment requirements for Terraform generation.

    Returns:
        Summary of generated Terraform.
    """
    deps = ctx.deps
    sid = str(deps.session_id)

    # Guard: only generate terraform after plan approval
    if deps.session.chat_flow_phase != "plan_generated":
        return "Error: Cannot generate Terraform without an approved plan. The plan must be approved first."

    if deps._context is None:
        return "Error: build_context_lake() must be called first."

    await chat_websocket_manager.publish_tool_execution(
        sid, "generate_terraform", "running",
        inputs={"user_requirements": user_requirements},
    )
    await chat_websocket_manager.publish_deployment_phase(sid, "planning")

    try:
        effective_requirements, required_resource_types, forbidden_resource_types = (
            _resolve_terraform_generation_constraints(
                session=deps.session,
                user_requirements=user_requirements,
            )
        )

        # Reuse the shared _generate_terraform helper
        from src.api.chat import _generate_terraform as _do_generate_terraform

        terraform, terraform_files, result_metadata = await _do_generate_terraform(
            context=deps._context,
            user_requirements=effective_requirements,
            required_resource_types=required_resource_types,
            forbidden_resource_types=forbidden_resource_types,
        )

        # Store results in session
        await chat_service.set_terraform_result(
            session_id=deps.session_id,
            result=result_metadata,
            terraform_files=terraform_files,
            target_repository=deps.repo_full_name,
            user_id=deps.user_uuid,
        )
        await chat_service.set_chat_flow_phase(
            session_id=deps.session_id,
            phase="terraform_generated",
            user_id=deps.user_uuid,
        )

        # Update in-memory session to reflect DB state
        deps.session = deps.session.model_copy(
            update={
                "chat_flow_phase": "terraform_generated",
            }
        )

        # Build rich components
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(terraform, terraform_files)
        deps._pending_components.extend(components)

        # Publish terraform_generated so frontend shows approval buttons
        await chat_websocket_manager.publish_terraform_generated(
            session_id=sid,
            terraform_files=terraform_files,
            estimated_cost=terraform.total_monthly_cost,
            resources=terraform.resources_created,
            warnings=terraform.warnings,
        )

        summary = (
            f"Terraform generated: {terraform.resource_count} resources. "
            f"Estimated cost: ${terraform.total_monthly_cost:.2f}/mo. "
            f"Files: {', '.join(terraform_files.keys())}."
        )

        await chat_websocket_manager.publish_deployment_phase(sid, "validating")
        await chat_websocket_manager.publish_tool_execution(
            sid, "generate_terraform", "success", output=summary,
        )

        return summary
    except Exception as exc:
        await chat_websocket_manager.publish_tool_execution(
            sid, "generate_terraform", "error", error=str(exc),
        )
        raise


async def ask_clarifying_question(
    ctx: RunContext[OrchestratorDeps],
    question: str,
    options: list[str] | None = None,
) -> str:
    """Ask the user a clarifying question before proceeding.

    Use this when you need more information to make a good deployment decision.

    Args:
        ctx: Run context with deps.
        question: The question to ask the user.
        options: Optional predefined answer choices.

    Returns:
        Confirmation that the question was sent.
    """
    deps = ctx.deps
    sid = str(deps.session_id)
    question_id = str(uuid.uuid4())

    await chat_websocket_manager.publish_user_question(
        session_id=sid,
        question_id=question_id,
        question=question,
        options=options,
    )

    return f"Question sent to user: {question}"


async def request_user_decision(
    ctx: RunContext[OrchestratorDeps],
    decision_type: str,
    title: str,
    description: str,
    options: list[dict[str, str]],
    context_data: dict[str, Any] | None = None,
) -> str:
    """Present a structured decision to the user and wait for their choice.

    Use this after generating a deployment plan to let the user approve or modify.

    Args:
        ctx: Run context with deps.
        decision_type: One of "plan_approval", "terraform_approval".
        title: Display title (e.g., "Deployment Plan Ready").
        description: Brief summary (e.g., "DigitalOcean droplet in NYC1, $6/mo").
        options: List of {id, label, description, variant} dicts.
                 variant: "primary", "secondary", or "danger".
        context_data: Rich context to display (assumptions, risks, cost, resources).
    """
    deps = ctx.deps
    sid = str(deps.session_id)
    decision_id = str(uuid.uuid4())

    await chat_websocket_manager.publish_decision_requested(
        session_id=sid,
        decision_id=decision_id,
        decision_type=decision_type,
        title=title,
        description=description,
        options=options,
        context=context_data,
    )

    return f"Decision requested from user: {title} (type: {decision_type})"


VALID_COMPONENTS = {
    "deployment-list",
    "deployment-detail",
    "infra-overview",
    "cost-breakdown",
    "repo-list",
    "provider-status",
    "drift-alert",
}


async def render_component(
    ctx: RunContext[OrchestratorDeps],
    component_id: str,
    props: dict[str, Any] | None = None,
    placement: str = "inline",
) -> str:
    """Render a rich UI component in the chat for the user.

    Use this to show interactive components like deployment lists,
    infrastructure overviews, cost breakdowns, etc. instead of plain text.

    Available components:
    - "deployment-list": Show all deployments with status, cost, dates
    - "deployment-detail": Show details for a specific deployment. Props: {deployment_id: string}
    - "infra-overview": Show live infrastructure resources and health
    - "cost-breakdown": Show monthly cost breakdown by resource
    - "repo-list": Show connected repositories with analysis status
    - "provider-status": Show configured cloud providers and their status
    - "drift-alert": Show infrastructure drift detection. Props: {deployment_id: string, drifted_resources?: string[], message?: string}

    Args:
        ctx: Run context with deps.
        component_id: The component to render (see available list above).
        props: Optional props to pass to the component (e.g., filters, limits).
        placement: Where to render: "inline" (in chat flow) or "panel" (sidebar).

    Returns:
        Confirmation that the component was rendered.
    """
    deps = ctx.deps
    sid = str(deps.session_id)

    if component_id not in VALID_COMPONENTS:
        return f"Error: Unknown component '{component_id}'. Available: {', '.join(sorted(VALID_COMPONENTS))}"

    await chat_websocket_manager.publish_render_component(
        session_id=sid,
        component_id=component_id,
        props=props or {},
        placement=placement,
    )

    return f"Rendered '{component_id}' component for the user."


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


async def run_orchestrator(
    deps: OrchestratorDeps,
    user_message: str,
) -> str:
    """Run the orchestrator agent for a single user turn.

    Streams text tokens via WebSocket as the agent generates its response.
    Tool side-effects (plan generation, terraform generation) publish their
    own WebSocket events.
    """
    from src.services.agents.factory import get_agent_factory

    factory = get_agent_factory()
    agent = create_orchestrator_agent(factory.model)
    instructions = _build_orchestrator_prompt(deps)

    # Build message history for context (extract only role/content keys)
    history: list[dict[str, str]] | None = (
        [{"role": m["role"], "content": m["content"]} for m in deps.message_history] if deps.message_history else None
    )

    full_response_parts: list[str] = []
    sid = str(deps.session_id)

    async def _stream_handler(
        _ctx: RunContext[OrchestratorDeps],
        events: AsyncIterable[AgentStreamEvent],
    ) -> None:
        """Stream text deltas to WebSocket as they arrive."""
        async for event in events:
            if isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                token = event.delta.content_delta
                full_response_parts.append(token)
                await chat_websocket_manager.publish_token(sid, token)

    try:
        result = await agent.run(
            user_message,
            deps=deps,
            message_history=history,
            instructions=instructions,
            event_stream_handler=_stream_handler,
        )

        # If agent returned output but stream handler didn't capture it
        # (e.g., no streaming from model), publish the full response
        if not full_response_parts and result.output:
            await chat_websocket_manager.publish_token(sid, result.output)
            return result.output

        return "".join(full_response_parts) or result.output

    except Exception:
        logger.exception("Orchestrator failed for session %s", deps.session_id)
        raise
