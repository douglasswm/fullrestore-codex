"""
OpenTofu executor for Terraform operations.
T066 [US1] - OpenTofu command execution wrapper.
"""

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from src.services.security.scrubber import SecretScrubber

logger = logging.getLogger(__name__)


class TofuExecutionResult(BaseModel):
    """Result from OpenTofu execution."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    plan_output: str | None = None
    outputs: dict[str, Any] = {}
    changes: dict[str, int] = {}  # add, change, destroy counts


class TofuExecutor:
    """Executor for OpenTofu/Terraform commands."""

    def __init__(self, binary: str = "tofu") -> None:
        """Initialize executor.

        Args:
            binary: Path to tofu/terraform binary
        """
        self.binary = binary

    async def init(
        self,
        work_dir: Path,
        backend_config: dict[str, str] | None = None,
        upgrade: bool = False,
    ) -> TofuExecutionResult:
        """Initialize Terraform working directory.

        Args:
            work_dir: Working directory with Terraform files
            backend_config: Backend configuration options
            upgrade: Upgrade providers and modules

        Returns:
            Execution result
        """
        cmd = [self.binary, "init", "-input=false"]

        if upgrade:
            cmd.append("-upgrade")

        if backend_config:
            for key, value in backend_config.items():
                cmd.extend(["-backend-config", f"{key}={value}"])

        return await self._run_command(cmd, work_dir)

    async def validate(self, work_dir: Path) -> TofuExecutionResult:
        """Validate Terraform configuration.

        Args:
            work_dir: Working directory

        Returns:
            Execution result
        """
        cmd = [self.binary, "validate", "-json"]
        return await self._run_command(cmd, work_dir)

    async def plan(
        self,
        work_dir: Path,
        var_file: str | None = None,
        out_file: str = "tfplan",
        destroy: bool = False,
    ) -> TofuExecutionResult:
        """Create execution plan with JSON output parsing.

        Args:
            work_dir: Working directory
            var_file: Path to variables file
            out_file: Output plan file name
            destroy: Create destroy plan

        Returns:
            Execution result with accurate change counts
        """
        # First, run plan and save to file
        cmd = [self.binary, "plan", "-input=false", f"-out={out_file}"]

        if var_file:
            cmd.extend(["-var-file", var_file])

        if destroy:
            cmd.append("-destroy")

        result = await self._run_command(cmd, work_dir)

        # Store original plan output for fallback text parsing
        plan_text_output = result.stdout

        # If plan succeeded, get JSON representation for accurate parsing
        if result.success:
            result.changes = await self._get_plan_changes_json(work_dir, out_file, plan_text_output)
            result.plan_output = plan_text_output

        return result

    async def _get_plan_changes_json(
        self,
        work_dir: Path,
        plan_file: str,
        plan_text_output: str,
    ) -> dict[str, int]:
        """Get plan changes using JSON output.

        Args:
            work_dir: Working directory
            plan_file: Plan file to analyze
            plan_text_output: Original plan text output (for fallback)

        Returns:
            Dict with add, change, destroy counts
        """
        changes = {"add": 0, "change": 0, "destroy": 0}

        # Use tofu show -json to get machine-readable plan
        cmd = [self.binary, "show", "-json", plan_file]
        result = await self._run_command(cmd, work_dir)

        if not result.success or not result.stdout:
            # Fall back to text parsing using ORIGINAL plan output, not JSON stdout
            return self._parse_plan_changes_text(plan_text_output)

        try:
            plan_json = json.loads(result.stdout)

            # Parse resource changes from JSON structure
            resource_changes = plan_json.get("resource_changes", [])

            for resource in resource_changes:
                change = resource.get("change", {})
                actions = change.get("actions", [])

                # Handle single actions
                if actions == ["create"]:
                    changes["add"] += 1
                elif actions == ["delete"]:
                    changes["destroy"] += 1
                elif actions == ["update"]:
                    changes["change"] += 1
                # Handle replace actions (both orderings)
                elif set(actions) == {"create", "delete"}:
                    # Replace = destroy + create (handles both ["create", "delete"] and ["delete", "create"])
                    changes["add"] += 1
                    changes["destroy"] += 1
                # "no-op" and "read" actions are intentionally ignored

        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Failed to parse plan JSON: {e}")
            # Fall back to text parsing using ORIGINAL plan output
            return self._parse_plan_changes_text(plan_text_output)

        return changes

    async def apply(
        self,
        work_dir: Path,
        plan_file: str | None = None,
        auto_approve: bool = False,
    ) -> TofuExecutionResult:
        """Apply Terraform changes.

        Args:
            work_dir: Working directory
            plan_file: Pre-created plan file
            auto_approve: Skip confirmation

        Returns:
            Execution result
        """
        cmd = [self.binary, "apply", "-input=false"]

        if auto_approve:
            cmd.append("-auto-approve")

        if plan_file:
            cmd.append(plan_file)

        result = await self._run_command(cmd, work_dir)

        # Get outputs after successful apply
        if result.success:
            outputs_result = await self.output(work_dir)
            if outputs_result.success:
                result.outputs = outputs_result.outputs

        return result

    async def destroy(
        self,
        work_dir: Path,
        auto_approve: bool = False,
    ) -> TofuExecutionResult:
        """Destroy Terraform-managed infrastructure.

        Args:
            work_dir: Working directory
            auto_approve: Skip confirmation

        Returns:
            Execution result
        """
        cmd = [self.binary, "destroy", "-input=false"]

        if auto_approve:
            cmd.append("-auto-approve")

        return await self._run_command(cmd, work_dir)

    async def output(
        self,
        work_dir: Path,
        name: str | None = None,
    ) -> TofuExecutionResult:
        """Get Terraform outputs.

        Args:
            work_dir: Working directory
            name: Specific output name (optional)

        Returns:
            Execution result with outputs
        """
        cmd = [self.binary, "output", "-json"]

        if name:
            cmd.append(name)

        result = await self._run_command(cmd, work_dir)

        if result.success and result.stdout:
            try:
                outputs_json = json.loads(result.stdout)
                if name:
                    result.outputs = {name: outputs_json.get("value")}
                else:
                    result.outputs = {k: v.get("value") for k, v in outputs_json.items()}
            except json.JSONDecodeError:
                pass

        return result

    async def state_list(self, work_dir: Path) -> TofuExecutionResult:
        """List resources in state.

        Args:
            work_dir: Working directory

        Returns:
            Execution result
        """
        cmd = [self.binary, "state", "list"]
        return await self._run_command(cmd, work_dir)

    async def state_show(
        self,
        work_dir: Path,
        resource: str,
    ) -> TofuExecutionResult:
        """Show resource in state.

        Args:
            work_dir: Working directory
            resource: Resource address

        Returns:
            Execution result
        """
        cmd = [self.binary, "state", "show", resource]
        return await self._run_command(cmd, work_dir)

    async def refresh(self, work_dir: Path) -> TofuExecutionResult:
        """Refresh state from infrastructure.

        Args:
            work_dir: Working directory

        Returns:
            Execution result
        """
        cmd = [self.binary, "refresh", "-input=false"]
        return await self._run_command(cmd, work_dir)

    async def fmt(
        self,
        work_dir: Path,
        check: bool = False,
    ) -> TofuExecutionResult:
        """Format Terraform files.

        Args:
            work_dir: Working directory
            check: Check only, don't modify

        Returns:
            Execution result
        """
        cmd = [self.binary, "fmt", "-recursive"]

        if check:
            cmd.append("-check")

        return await self._run_command(cmd, work_dir)

    async def _run_command(
        self,
        cmd: list[str],
        work_dir: Path,
        env: dict[str, str] | None = None,
        timeout: int = 600,
    ) -> TofuExecutionResult:
        """Run a command.

        Args:
            cmd: Command and arguments
            work_dir: Working directory
            env: Environment variables
            timeout: Timeout in seconds

        Returns:
            Execution result
        """
        # Build environment
        run_env = os.environ.copy()
        run_env["TF_IN_AUTOMATION"] = "true"
        run_env["TF_INPUT"] = "false"

        if env:
            run_env.update(env)

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(work_dir),
                env=run_env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout,
                )
            except TimeoutError:
                process.kill()
                await process.wait()
                return TofuExecutionResult(
                    success=False,
                    exit_code=-1,
                    stdout="",
                    stderr="Command timed out",
                )

            # SECURITY: Scrub secrets from output to prevent leakage
            raw_stdout = stdout.decode("utf-8", errors="replace")
            raw_stderr = stderr.decode("utf-8", errors="replace")

            return TofuExecutionResult(
                success=process.returncode == 0,
                exit_code=process.returncode or 0,
                stdout=SecretScrubber.scrub(raw_stdout),
                stderr=SecretScrubber.scrub(raw_stderr),
            )

        except FileNotFoundError:
            return TofuExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Binary not found: {self.binary}",
            )
        except Exception as e:
            return TofuExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=str(e),
            )

    def _parse_plan_changes_text(self, output: str) -> dict[str, int]:
        """Fallback text-based parsing for plan changes.

        Args:
            output: Plan command stdout

        Returns:
            Dict with add, change, destroy counts
        """
        changes = {"add": 0, "change": 0, "destroy": 0}

        # Look for summary line like "Plan: 1 to add, 0 to change, 0 to destroy."
        pattern = r"(\d+) to add, (\d+) to change, (\d+) to destroy"
        match = re.search(pattern, output)

        if match:
            changes["add"] = int(match.group(1))
            changes["change"] = int(match.group(2))
            changes["destroy"] = int(match.group(3))

        return changes

    async def is_available(self) -> bool:
        """Check if tofu/terraform is available.

        Returns:
            True if binary is available
        """
        try:
            process = await asyncio.create_subprocess_exec(
                self.binary,
                "version",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await process.wait()
            return process.returncode == 0
        except Exception:
            return False

    async def get_version(self) -> str | None:
        """Get tofu/terraform version.

        Returns:
            Version string or None
        """
        try:
            process = await asyncio.create_subprocess_exec(
                self.binary,
                "version",
                "-json",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            stdout, _ = await process.communicate()

            if process.returncode == 0:
                data = json.loads(stdout.decode("utf-8"))
                version = data.get("terraform_version")
                return str(version) if version else None

        except Exception as e:
            logger.debug(f"Failed to get {self.binary} version: {type(e).__name__}")

        return None


# Singleton instance
tofu_executor = TofuExecutor()
