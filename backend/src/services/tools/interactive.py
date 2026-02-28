"""Interactive tools for AI agent-user communication.

These tools enable the agent to pause and interact with users:
- Asking clarifying questions
- Requesting approvals
- Presenting options

All tools are COGNITIVE category (available in PLAN mode).
"""

import logging
import uuid
from typing import Any

from src.services.tools.registry import ToolCategory, tool_registry

logger = logging.getLogger(__name__)


# =============================================================================
# Tool Handlers
# =============================================================================


async def ask_user_question(
    question: str,
    options: list[str] | None = None,
    allow_freeform: bool = True,
    context: str | None = None,
) -> dict[str, Any]:
    """Ask the user a clarifying question and pause for their response.

    This tool pauses the agentic loop and waits for user input.
    Use when you need clarification about:
    - Ambiguous requirements
    - User preferences (e.g., region, instance size)
    - Critical decisions before proceeding

    Args:
        question: The question to ask the user
        options: Optional list of predefined answer options
        allow_freeform: Whether to allow free-form text answers (default True)
        context: Optional context explaining why you're asking

    Returns:
        Result indicating the question was sent (actual answer comes later)
    """
    question_id = str(uuid.uuid4())

    return {
        "requires_response": True,
        "question_id": question_id,
        "question": question,
        "options": options,
        "allow_freeform": allow_freeform,
        "context": context,
        "status": "waiting_for_user",
        "message": "Question sent to user. Waiting for response.",
    }


async def present_options(
    title: str,
    options: list[dict[str, Any]],
    description: str | None = None,
) -> dict[str, Any]:
    """Present a set of options to the user for selection.

    Use for presenting choices like:
    - Infrastructure sizing options with cost implications
    - Provider/region selections
    - Feature toggles

    Args:
        title: Title for the options display
        options: List of options, each with 'id', 'label', and optional 'description', 'cost'
        description: Optional description explaining the choice

    Returns:
        Result indicating options were presented (selection comes later)
    """
    question_id = str(uuid.uuid4())

    # Build formatted options for display
    formatted_options = []
    for opt in options:
        formatted = {
            "id": opt.get("id", str(uuid.uuid4())),
            "label": opt.get("label", "Option"),
            "description": opt.get("description"),
        }
        if "cost" in opt:
            formatted["cost"] = opt["cost"]
        if "recommended" in opt:
            formatted["recommended"] = opt["recommended"]
        formatted_options.append(formatted)

    return {
        "requires_response": True,
        "question_id": question_id,
        "type": "options",
        "title": title,
        "description": description,
        "options": formatted_options,
        "status": "waiting_for_selection",
        "message": "Options presented to user. Waiting for selection.",
    }


async def request_confirmation(
    action: str,
    details: dict[str, Any] | None = None,
    risks: list[str] | None = None,
) -> dict[str, Any]:
    """Request user confirmation before proceeding with an action.

    Use for actions that:
    - Have cost implications
    - Make changes to infrastructure
    - Are difficult to reverse

    Args:
        action: Description of the action requiring confirmation
        details: Additional details about the action
        risks: List of risks or implications

    Returns:
        Result indicating confirmation was requested (approval comes later)
    """
    confirmation_id = str(uuid.uuid4())

    return {
        "requires_response": True,
        "confirmation_id": confirmation_id,
        "type": "confirmation",
        "action": action,
        "details": details,
        "risks": risks or [],
        "status": "waiting_for_confirmation",
        "message": "Confirmation requested. Waiting for user approval.",
    }


# =============================================================================
# Register Tools
# =============================================================================


def register_interactive_tools() -> None:
    """Register all interactive tools with the global registry."""

    tool_registry.register(
        name="ask_user_question",
        description=(
            "Ask the user a clarifying question and pause for their response. "
            "Use when you need clarification about ambiguous requirements, "
            "user preferences, or critical decisions. The agentic loop will "
            "pause until the user responds."
        ),
        category=ToolCategory.COGNITIVE,
        input_schema={
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "The question to ask the user",
                },
                "options": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional predefined answer options",
                },
                "allow_freeform": {
                    "type": "boolean",
                    "description": "Whether to allow free-form text answers",
                    "default": True,
                },
                "context": {
                    "type": "string",
                    "description": "Context explaining why you're asking",
                },
            },
            "required": ["question"],
        },
        handler=ask_user_question,
    )

    tool_registry.register(
        name="present_options",
        description=(
            "Present a set of options to the user for selection. "
            "Use for presenting infrastructure choices, sizing options, "
            "or configuration selections with cost implications."
        ),
        category=ToolCategory.COGNITIVE,
        input_schema={
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Title for the options display",
                },
                "options": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "label": {"type": "string"},
                            "description": {"type": "string"},
                            "cost": {"type": "string"},
                            "recommended": {"type": "boolean"},
                        },
                        "required": ["label"],
                    },
                    "description": "List of options with label, optional description and cost",
                },
                "description": {
                    "type": "string",
                    "description": "Description explaining the choice",
                },
            },
            "required": ["title", "options"],
        },
        handler=present_options,
    )

    tool_registry.register(
        name="request_confirmation",
        description=(
            "Request user confirmation before proceeding with an action. "
            "Use for actions with cost implications, infrastructure changes, "
            "or actions that are difficult to reverse."
        ),
        category=ToolCategory.COGNITIVE,
        input_schema={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Description of the action requiring confirmation",
                },
                "details": {
                    "type": "object",
                    "description": "Additional details about the action",
                    "additionalProperties": True,
                },
                "risks": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of risks or implications",
                },
            },
            "required": ["action"],
        },
        handler=request_confirmation,
    )


# Auto-register on import
register_interactive_tools()
