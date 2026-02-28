"""
OPA (Open Policy Agent) wrapper for policy evaluation.
T180 [US - Security Pipeline]
"""

import asyncio
import json
import logging
import tempfile
from pathlib import Path
from typing import Any

from src.security.base import SecurityResult

logger = logging.getLogger(__name__)

# SECURITY: Default policy that denies all deployments
# Explicit policies must be configured to allow deployments
# This implements deny-by-default (security best practice)
DEFAULT_POLICY = """
package deployment

# Deny by default - explicit policies required for production deployments
default allow = false

# Violations list for reporting blocked deployments
violations[msg] {
    not allow
    msg := "No explicit deployment policy configured. Configure a policy to allow deployments."
}
"""


class OPAEvaluator:
    """Wrapper for Open Policy Agent policy evaluation."""

    def __init__(self, policy_dir: str | None = None) -> None:
        """
        Initialize the OPA evaluator.

        Args:
            policy_dir: Directory containing Rego policy files.
        """
        self.command = "opa"
        self.policy_dir = policy_dir

    async def evaluate(
        self,
        input_data: dict[str, Any],
        policy: str | None = None,
    ) -> SecurityResult:
        """
        Evaluate input data against OPA policies.

        Args:
            input_data: The input data to evaluate (e.g., deployment config).
            policy: Optional inline Rego policy string.

        Returns:
            SecurityResult with policy evaluation results.
        """
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmppath = Path(tmpdir)

                # Write input data
                input_path = tmppath / "input.json"
                input_path.write_text(json.dumps(input_data))

                # Determine policy source
                if policy:
                    policy_path = tmppath / "policy.rego"
                    policy_path.write_text(policy)
                    data_path = str(policy_path)
                elif self.policy_dir:
                    data_path = self.policy_dir
                else:
                    default_policy_path = tmppath / "default.rego"
                    default_policy_path.write_text(DEFAULT_POLICY)
                    data_path = str(default_policy_path)

                # Build and execute command
                cmd_args = [
                    self.command,
                    "eval",
                    "--format",
                    "json",
                    "--input",
                    str(input_path),
                    "--data",
                    data_path,
                    "data.deployment",
                ]

                proc = await asyncio.create_subprocess_exec(
                    *cmd_args,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )

                stdout, stderr = await proc.communicate()

                if proc.returncode != 0:
                    error_msg = stderr.decode() if stderr else f"opa exited with code {proc.returncode}"
                    logger.error(f"OPA error: {error_msg}")
                    return SecurityResult(
                        passed=False,
                        message=f"OPA evaluation error: {error_msg}",
                        should_block=True,
                        error=error_msg,
                        violations=[],
                    )

                return self._parse_result(stdout)

        except FileNotFoundError:
            error_msg = "opa command not found - ensure it is installed"
            logger.error(error_msg)
            return SecurityResult(
                passed=False,
                message=error_msg,
                should_block=True,
                error=error_msg,
                violations=[],
            )
        except Exception as e:
            error_msg = f"Unexpected error during OPA evaluation: {e!s}"
            logger.exception(error_msg)
            return SecurityResult(
                passed=False,
                message=error_msg,
                should_block=True,
                error=str(e),
                violations=[],
            )

    def _parse_result(self, stdout: bytes) -> SecurityResult:
        """Parse OPA evaluation output into SecurityResult."""
        try:
            result = json.loads(stdout.decode()) if stdout else {}
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse OPA output: {e}")
            return SecurityResult(
                passed=False,
                message="Failed to parse OPA output",
                should_block=True,
                error=str(e),
                violations=[],
            )

        # OPA returns: {"result": [{"expressions": [{"value": ...}]}]}
        expressions = result.get("result", [{}])[0].get("expressions", [{}])
        if not expressions:
            return SecurityResult(
                passed=True,
                message="No policy evaluation result",
                should_block=False,
                violations=[],
            )

        value = expressions[0].get("value", {})

        # Handle boolean result
        if isinstance(value, bool):
            return SecurityResult(
                passed=value,
                message="Policy evaluation passed" if value else "Policy evaluation failed",
                should_block=not value,
                violations=[],
            )

        # Handle structured result with allow and violations
        if isinstance(value, dict):
            # SECURITY: Default to deny if allow not explicitly set
            allow = value.get("allow", False)
            violations_raw = value.get("violations", [])

            violations = [
                {"message": v.get("message", str(v)) if isinstance(v, dict) else str(v)} for v in violations_raw
            ]

            if not allow or violations:
                return SecurityResult(
                    passed=False,
                    message=f"Policy violations: {len(violations)} found",
                    should_block=True,
                    violations=violations,
                )

            return SecurityResult(
                passed=True,
                message="All policy checks passed",
                should_block=False,
                violations=[],
            )

        # Unknown format - default to deny for security
        return SecurityResult(
            passed=False,
            message="Policy evaluation returned unknown format - blocking by default",
            should_block=True,
            violations=[{"message": "Unknown policy result format"}],
        )
