"""
Checkov wrapper for Infrastructure-as-Code scanning.
T179 [US - Security Pipeline]
"""

import asyncio
import json
import logging

from src.security.base import SecurityResult

logger = logging.getLogger(__name__)


class CheckovScanner:
    """Wrapper for Checkov IaC security scanner."""

    def __init__(self) -> None:
        """Initialize the Checkov scanner."""
        self.command = "checkov"

    async def scan(self, directory: str) -> SecurityResult:
        """
        Scan a directory containing IaC files (Terraform, etc.).

        Args:
            directory: Path to the directory containing IaC files.

        Returns:
            SecurityResult with failed checks if violations found.
        """
        try:
            # Note: Using create_subprocess_exec (array form) prevents shell injection
            # This is the Python equivalent of Node's execFile vs exec
            process = await asyncio.create_subprocess_exec(
                self.command,
                "-d",
                directory,
                "--output",
                "json",
                "--quiet",
                "--compact",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await process.communicate()

            # Checkov returns 1 when checks fail, 0 when all pass
            if process.returncode not in (0, 1):
                error_msg = stderr.decode() if stderr else f"checkov exited with code {process.returncode}"
                logger.error(f"Checkov error: {error_msg}")
                return SecurityResult.error_result(f"Checkov scan error: {error_msg}")

            # Parse JSON output
            try:
                results = json.loads(stdout.decode()) if stdout else {}
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse checkov output: {e}")
                return SecurityResult.error_result(f"Failed to parse checkov output: {e}")

            # Extract failed checks
            failed_checks = []
            results_section = results.get("results", {})
            failed_checks_raw = results_section.get("failed_checks", [])

            for check in failed_checks_raw:
                failed_checks.append(
                    {
                        "check_id": check.get("check_id", "unknown"),
                        "check_name": check.get("check_name", ""),
                        "file_path": check.get("file_path", ""),
                        "resource": check.get("resource", ""),
                        "guideline": check.get("guideline", ""),
                    }
                )

            passed_count = results.get("passed", 0)
            failed_count = results.get("failed", len(failed_checks))
            skipped_count = results.get("skipped", 0)

            if failed_checks:
                return SecurityResult(
                    passed=False,
                    message=f"IaC scan: {failed_count} failed, {passed_count} passed, {skipped_count} skipped",
                    should_block=True,
                    failed_checks=failed_checks,
                )

            return SecurityResult.success(f"IaC scan passed: {passed_count} checks passed, {skipped_count} skipped")

        except FileNotFoundError:
            error_msg = "checkov command not found - ensure it is installed"
            logger.error(error_msg)
            return SecurityResult.error_result(error_msg)
        except Exception as e:
            error_msg = f"Unexpected error during checkov scan: {e!s}"
            logger.exception(error_msg)
            return SecurityResult.error_result(error_msg)
