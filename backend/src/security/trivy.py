"""
Trivy wrapper for vulnerability scanning.
T178 [US - Security Pipeline]
"""

import asyncio
import json
import logging

from src.security.base import SecurityResult

logger = logging.getLogger(__name__)

# Severity levels in order of priority
SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]


class TrivyScanner:
    """Wrapper for Trivy vulnerability scanner."""

    def __init__(self, severity_threshold: str = "CRITICAL") -> None:
        """
        Initialize the Trivy scanner.

        Args:
            severity_threshold: Minimum severity to block on (CRITICAL, HIGH, MEDIUM, LOW).
        """
        self.command = "trivy"
        self.severity_threshold = severity_threshold.upper()

    def _is_blocking_severity(self, severity: str) -> bool:
        """Check if a severity level should block deployment."""
        try:
            threshold_idx = SEVERITY_ORDER.index(self.severity_threshold)
            severity_idx = SEVERITY_ORDER.index(severity.upper())
            return severity_idx <= threshold_idx
        except ValueError:
            # Unknown severity - treat as blocking to be safe
            return True

    async def scan_image(self, image_ref: str) -> SecurityResult:
        """
        Scan a container image for vulnerabilities.

        Args:
            image_ref: Container image reference (e.g., "myapp:latest").

        Returns:
            SecurityResult with vulnerability findings.
        """
        return await self._run_scan(["image", image_ref])

    async def scan_fs(self, path: str) -> SecurityResult:
        """
        Scan a filesystem path for vulnerabilities.

        Args:
            path: Filesystem path to scan.

        Returns:
            SecurityResult with vulnerability findings.
        """
        return await self._run_scan(["fs", path])

    async def _run_scan(self, scan_args: list[str]) -> SecurityResult:
        """
        Run trivy scan with the given arguments.

        Args:
            scan_args: Arguments for trivy scan command.

        Returns:
            SecurityResult with vulnerability findings.
        """
        try:
            # Note: Using create_subprocess_exec (array form) prevents shell injection
            # This is the Python equivalent of Node's execFile vs exec
            process = await asyncio.create_subprocess_exec(
                self.command,
                *scan_args,
                "--format",
                "json",
                "--quiet",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await process.communicate()

            # Trivy returns 0 even when vulnerabilities found (unless using --exit-code)
            if process.returncode != 0 and not stdout:
                error_msg = stderr.decode() if stderr else f"trivy exited with code {process.returncode}"
                logger.error(f"Trivy error: {error_msg}")
                return SecurityResult(
                    passed=False,
                    message=f"Trivy scan error: {error_msg}",
                    should_block=True,
                    error=error_msg,
                    vulnerabilities=[],
                )

            # Parse results
            try:
                results = json.loads(stdout.decode()) if stdout else {}
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse trivy output: {e}")
                return SecurityResult(
                    passed=False,
                    message="Failed to parse trivy output",
                    should_block=True,
                    error=str(e),
                    vulnerabilities=[],
                )

            # Extract vulnerabilities from results
            vulnerabilities = []
            results_list = results.get("Results", [])

            for result in results_list:
                for vuln in result.get("Vulnerabilities", []) or []:
                    vulnerabilities.append(
                        {
                            "id": vuln.get("VulnerabilityID", "unknown"),
                            "severity": vuln.get("Severity", "UNKNOWN"),
                            "package": vuln.get("PkgName", "unknown"),
                            "installed_version": vuln.get("InstalledVersion", ""),
                            "fixed_version": vuln.get("FixedVersion", ""),
                            "title": vuln.get("Title", ""),
                            "target": result.get("Target", ""),
                        }
                    )

            # Check if any vulnerabilities are blocking
            blocking_vulns = [v for v in vulnerabilities if self._is_blocking_severity(v["severity"])]

            if blocking_vulns:
                severity_counts = {}
                for v in blocking_vulns:
                    sev = v["severity"]
                    severity_counts[sev] = severity_counts.get(sev, 0) + 1

                summary = ", ".join([f"{count} {sev}" for sev, count in severity_counts.items()])

                return SecurityResult(
                    passed=False,
                    message=f"Found vulnerabilities: {summary}",
                    should_block=True,
                    vulnerabilities=vulnerabilities,
                )

            # No blocking vulnerabilities
            return SecurityResult(
                passed=True,
                message=f"No {self.severity_threshold} or higher vulnerabilities found",
                should_block=False,
                vulnerabilities=vulnerabilities,
            )

        except FileNotFoundError:
            error_msg = "trivy command not found - ensure it is installed"
            logger.error(error_msg)
            return SecurityResult(
                passed=False,
                message=error_msg,
                should_block=True,
                error=error_msg,
                vulnerabilities=[],
            )
        except Exception as e:
            error_msg = f"Unexpected error during trivy scan: {e!s}"
            logger.exception(error_msg)
            return SecurityResult(
                passed=False,
                message=error_msg,
                should_block=True,
                error=str(e),
                vulnerabilities=[],
            )
