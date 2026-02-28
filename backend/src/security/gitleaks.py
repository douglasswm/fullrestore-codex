"""
Gitleaks wrapper for secret detection.
T177 [US - Security Pipeline]
"""

import asyncio
import json
import logging

from src.security.base import SecurityResult

logger = logging.getLogger(__name__)


class GitleaksScanner:
    """Wrapper for gitleaks secret detection tool."""

    def __init__(self) -> None:
        """Initialize the gitleaks scanner."""
        self.command = "gitleaks"

    async def scan(self, repo_path: str) -> SecurityResult:
        """
        Scan a repository path for secrets using gitleaks.

        Args:
            repo_path: Path to the repository to scan.

        Returns:
            SecurityResult with findings if secrets detected.
        """
        try:
            # Using create_subprocess_exec (not shell) to prevent command injection
            process = await asyncio.create_subprocess_exec(
                self.command,
                "detect",
                "--source",
                repo_path,
                "--report-format",
                "json",
                "--report-path",
                "/dev/stdout",
                "--no-git",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await process.communicate()

            # gitleaks returns 1 when secrets are found, 0 when clean
            if process.returncode == 0:
                return SecurityResult.success("No secrets detected")

            if process.returncode == 1:
                # Secrets found - parse the JSON output
                try:
                    findings_raw = json.loads(stdout.decode()) if stdout else []
                    findings = [
                        {
                            "rule_id": f.get("RuleID", "unknown"),
                            "file": f.get("File", "unknown"),
                            "line": f.get("Line", 0),
                            "description": f.get("Description", ""),
                            # Don't include the actual secret in logs
                            "secret_preview": f.get("Secret", "")[:8] + "..." if f.get("Secret") else "",
                        }
                        for f in findings_raw
                    ]

                    return SecurityResult(
                        passed=False,
                        message=f"Found {len(findings)} secret(s) in repository",
                        should_block=True,
                        findings=findings,
                    )
                except json.JSONDecodeError:
                    # Couldn't parse output but secrets were found
                    return SecurityResult(
                        passed=False,
                        message="Secrets detected (could not parse details)",
                        should_block=True,
                        findings=[{"rule_id": "unknown", "file": "unknown", "line": 0}],
                    )

            # Other return codes indicate errors
            error_msg = stderr.decode() if stderr else f"gitleaks exited with code {process.returncode}"
            logger.error(f"Gitleaks error: {error_msg}")
            return SecurityResult.error_result(f"Gitleaks scan error: {error_msg}")

        except FileNotFoundError:
            error_msg = "gitleaks command not found - ensure it is installed"
            logger.error(error_msg)
            return SecurityResult.error_result(error_msg)
        except Exception as e:
            error_msg = f"Unexpected error during gitleaks scan: {e!s}"
            logger.exception(error_msg)
            return SecurityResult.error_result(error_msg)
