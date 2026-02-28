"""Tool executor for running agent tools.

Provides a framework for executing tools with permission checking,
input validation, timeout handling, and result formatting.
"""

import asyncio
import inspect
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from src.models.agent_session import AgentMode
from src.services.tools import ToolCall, ToolResult, tool_registry

logger = logging.getLogger(__name__)


class ToolExecutionRecord(BaseModel):
    """Record of a tool execution for history tracking."""

    tool_name: str
    inputs: dict[str, Any]
    result: ToolResult
    started_at: datetime
    completed_at: datetime
    duration_ms: float


class PendingApproval(BaseModel):
    """Record of a tool pending user approval."""

    approval_id: str
    tool_name: str
    inputs: dict[str, Any]
    reason: str | None = None


# Type for approval callback: (approval_id, tool_name, inputs, reason) -> awaitable bool (approved)
ApprovalCallback = Callable[[str, str, dict[str, Any], str | None], Awaitable[bool]]


class ToolExecutor:
    """Executor for agent tools with permission and validation."""

    DEFAULT_TIMEOUT = 30.0  # seconds

    def __init__(
        self,
        mode: AgentMode = AgentMode.PLAN,
        approval_callback: ApprovalCallback | None = None,
        skip_approval: bool = False,
    ) -> None:
        """Initialize executor with agent mode.

        Args:
            mode: Agent mode for permission checking
            approval_callback: Optional callback to request user approval for dangerous tools
            skip_approval: If True, skip approval for requires_approval tools (for resumed execution)
        """
        self.mode = mode
        self.approval_callback = approval_callback
        self.skip_approval = skip_approval
        self.execution_history: list[ToolExecutionRecord] = []
        self.pending_approvals: dict[str, PendingApproval] = {}

    async def execute(
        self,
        tool_name: str,
        inputs: dict[str, Any],
        timeout: float | None = None,
    ) -> ToolResult:
        """Execute a single tool.

        Args:
            tool_name: Name of the tool to execute
            inputs: Tool inputs
            timeout: Optional timeout override

        Returns:
            ToolResult with success/failure and output
        """
        started_at = datetime.utcnow()

        # Check if tool exists
        tool_def = tool_registry.get_tool(tool_name)
        if not tool_def:
            result = ToolResult(
                tool_name=tool_name,
                success=False,
                error=f"Unknown tool: {tool_name}",
            )
            self._record_execution(tool_name, inputs, result, started_at)
            return result

        # Check permissions
        if not tool_registry.is_tool_allowed(tool_name, self.mode):
            result = ToolResult(
                tool_name=tool_name,
                success=False,
                error=f"Tool '{tool_name}' requires APPLY mode",
            )
            self._record_execution(tool_name, inputs, result, started_at)
            return result

        # Get handler
        handler = tool_registry.get_handler(tool_name)
        if not handler:
            result = ToolResult(
                tool_name=tool_name,
                success=False,
                error=f"No handler registered for tool: {tool_name}",
            )
            self._record_execution(tool_name, inputs, result, started_at)
            return result

        # Validate inputs against schema
        validation_error = self._validate_inputs(tool_def.input_schema, inputs)
        if validation_error:
            result = ToolResult(
                tool_name=tool_name,
                success=False,
                error=f"Invalid inputs: {validation_error}",
            )
            self._record_execution(tool_name, inputs, result, started_at)
            return result

        # Check if tool requires approval
        if tool_def.requires_approval and not self.skip_approval:
            if self.approval_callback:
                approval_id = str(uuid.uuid4())
                reason = f"Tool '{tool_name}' requires approval before execution"

                # Store pending approval
                self.pending_approvals[approval_id] = PendingApproval(
                    approval_id=approval_id,
                    tool_name=tool_name,
                    inputs=inputs,
                    reason=reason,
                )

                # Request approval via callback
                approved = await self.approval_callback(approval_id, tool_name, inputs, reason)

                # Remove from pending
                self.pending_approvals.pop(approval_id, None)

                if not approved:
                    result = ToolResult(
                        tool_name=tool_name,
                        success=False,
                        error="Tool execution cancelled - approval denied by user",
                        requires_approval=True,
                    )
                    self._record_execution(tool_name, inputs, result, started_at)
                    return result
            else:
                # No callback - return pending result without executing
                result = ToolResult(
                    tool_name=tool_name,
                    success=True,
                    result={"pending_approval": True, "message": "Awaiting user approval"},
                    requires_approval=True,
                )
                self._record_execution(tool_name, inputs, result, started_at)
                return result

        # Execute with timeout
        try:
            effective_timeout = timeout or self.DEFAULT_TIMEOUT

            # Check if handler is async
            if inspect.iscoroutinefunction(handler):
                output = await asyncio.wait_for(
                    handler(**inputs),
                    timeout=effective_timeout,
                )
            else:
                # Run sync handler in executor
                loop = asyncio.get_event_loop()
                output = await asyncio.wait_for(
                    loop.run_in_executor(None, lambda: handler(**inputs)),
                    timeout=effective_timeout,
                )

            result = ToolResult(
                tool_name=tool_name,
                success=True,
                result=output,
                requires_approval=tool_def.requires_approval,
            )

        except TimeoutError:
            result = ToolResult(
                tool_name=tool_name,
                success=False,
                error=f"Tool execution timed out after {effective_timeout}s",
            )

        except Exception as e:
            logger.exception(f"Tool execution failed: {tool_name}")
            result = ToolResult(
                tool_name=tool_name,
                success=False,
                error=str(e),
            )

        self._record_execution(tool_name, inputs, result, started_at)
        return result

    async def execute_tool_call(
        self,
        tool_call: ToolCall,
        timeout: float | None = None,
    ) -> ToolResult:
        """Execute a tool call from Claude's response.

        Args:
            tool_call: ToolCall object from Claude
            timeout: Optional timeout override

        Returns:
            ToolResult for the tool call
        """
        return await self.execute(
            tool_name=tool_call.name,
            inputs=tool_call.inputs,
            timeout=timeout,
        )

    async def execute_batch(
        self,
        tool_calls: list[ToolCall],
        parallel: bool = False,
        timeout: float | None = None,
    ) -> list[ToolResult]:
        """Execute multiple tool calls.

        Args:
            tool_calls: List of tool calls to execute
            parallel: Whether to execute in parallel
            timeout: Optional timeout per tool

        Returns:
            List of ToolResults in same order as input
        """
        if parallel:
            tasks = [self.execute_tool_call(tc, timeout) for tc in tool_calls]
            return await asyncio.gather(*tasks)
        else:
            results = []
            for tc in tool_calls:
                result = await self.execute_tool_call(tc, timeout)
                results.append(result)
            return results

    def _validate_inputs(
        self,
        schema: dict[str, Any],
        inputs: dict[str, Any],
    ) -> str | None:
        """Validate inputs against JSON schema.

        Args:
            schema: JSON Schema for the tool
            inputs: Provided inputs

        Returns:
            Error message if invalid, None if valid
        """
        # Check required fields
        required = schema.get("required", [])
        properties = schema.get("properties", {})

        for field in required:
            if field not in inputs:
                return f"Missing required field: {field}"

        # Basic type checking
        for field, value in inputs.items():
            if field not in properties:
                continue  # Allow extra fields

            prop_schema = properties[field]
            expected_type = prop_schema.get("type")

            if expected_type == "string" and not isinstance(value, str):
                return f"Field '{field}' must be a string"
            elif expected_type == "integer" and not isinstance(value, int):
                return f"Field '{field}' must be an integer"
            elif expected_type == "boolean" and not isinstance(value, bool):
                return f"Field '{field}' must be a boolean"
            elif expected_type == "object" and not isinstance(value, dict):
                return f"Field '{field}' must be an object"
            elif expected_type == "array" and not isinstance(value, list):
                return f"Field '{field}' must be an array"

            # Check enum if specified
            enum_values = prop_schema.get("enum")
            if enum_values and value not in enum_values:
                return f"Field '{field}' must be one of: {', '.join(enum_values)}"

        return None

    def _record_execution(
        self,
        tool_name: str,
        inputs: dict[str, Any],
        result: ToolResult,
        started_at: datetime,
    ) -> None:
        """Record tool execution in history.

        Args:
            tool_name: Name of executed tool
            inputs: Tool inputs
            result: Execution result
            started_at: Execution start time
        """
        completed_at = datetime.utcnow()
        duration_ms = (completed_at - started_at).total_seconds() * 1000

        record = ToolExecutionRecord(
            tool_name=tool_name,
            inputs=inputs,
            result=result,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=duration_ms,
        )

        self.execution_history.append(record)

        # Log execution
        log_level = logging.INFO if result.success else logging.WARNING
        logger.log(
            log_level,
            f"Tool executed: {tool_name} - {'success' if result.success else 'failed'} ({duration_ms:.0f}ms)",
        )

    def get_history(self) -> list[ToolExecutionRecord]:
        """Get tool execution history."""
        return self.execution_history.copy()

    def clear_history(self) -> None:
        """Clear execution history."""
        self.execution_history.clear()

    def format_results_for_claude(
        self,
        results: list[tuple[str, ToolResult]],
    ) -> list[dict[str, Any]]:
        """Format tool results for Claude API tool_result content blocks.

        Args:
            results: List of (tool_use_id, ToolResult) tuples

        Returns:
            List of tool_result content blocks for Claude
        """
        content_blocks = []
        for tool_use_id, result in results:
            block = result.to_claude_result()
            block["tool_use_id"] = tool_use_id
            content_blocks.append(block)
        return content_blocks


# Convenience function for one-off tool execution
async def execute_tool(
    tool_name: str,
    inputs: dict[str, Any],
    mode: AgentMode = AgentMode.PLAN,
) -> ToolResult:
    """Execute a tool with default executor.

    Args:
        tool_name: Name of tool to execute
        inputs: Tool inputs
        mode: Agent mode for permissions

    Returns:
        ToolResult
    """
    executor = ToolExecutor(mode=mode)
    return await executor.execute(tool_name, inputs)
