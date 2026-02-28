"""
Base classes for security scanning tools.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SecurityResult:
    """Result of a security scan operation."""

    passed: bool
    """Whether the scan passed (no blocking issues found)."""

    message: str = ""
    """Human-readable summary message."""

    should_block: bool = False
    """Whether this result should block deployment."""

    error: str | None = None
    """Error message if the scan itself failed."""

    # Specific result fields (populated by different scanners)
    findings: list[dict[str, Any]] = field(default_factory=list)
    """Secret findings from gitleaks."""

    vulnerabilities: list[dict[str, Any]] = field(default_factory=list)
    """Vulnerability findings from trivy."""

    failed_checks: list[dict[str, Any]] = field(default_factory=list)
    """Failed IaC checks from checkov."""

    violations: list[dict[str, Any]] = field(default_factory=list)
    """Policy violations from OPA."""

    def __post_init__(self) -> None:
        """Set should_block based on passed if not explicitly set."""
        if not self.passed and not self.should_block:
            # If scan didn't pass, default to blocking
            self.should_block = True

    @classmethod
    def error_result(cls, message: str) -> "SecurityResult":
        """Create a SecurityResult for scan errors.

        Args:
            message: Error message describing what failed

        Returns:
            SecurityResult with passed=False, should_block=True
        """
        return cls(
            passed=False,
            message=message,
            should_block=True,
            error=message,
        )

    @classmethod
    def success(cls, message: str = "Scan passed") -> "SecurityResult":
        """Create a SecurityResult for successful scans.

        Args:
            message: Success message

        Returns:
            SecurityResult with passed=True
        """
        return cls(
            passed=True,
            message=message,
            should_block=False,
        )
