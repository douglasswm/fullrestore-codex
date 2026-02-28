"""
Security pipeline service for orchestrating security scans before deployment.
T183 [US - Security Pipeline]

Enhanced with:
- TerraformValidator: Runs tofu validate -json
- Severity-based filtering: CRITICAL=block, HIGH=warn
- ValidationPipelineResult: PR-ready markdown summaries
"""

from __future__ import annotations

import asyncio
import json
import logging
import tempfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from src.security.checkov import CheckovScanner
from src.security.gitleaks import GitleaksScanner
from src.security.opa import OPAEvaluator
from src.security.sbom import SBOMGenerator
from src.security.trivy import TrivyScanner

if TYPE_CHECKING:
    from src.models.terraform_output import TerraformOutput
    from src.security.base import SecurityResult
    from src.security.sbom import SBOMResult

logger = logging.getLogger(__name__)


# =============================================================================
# Severity Enum and Models for Enhanced Validation
# =============================================================================


class Severity(str, Enum):
    """Severity levels for security findings."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"

    @classmethod
    def from_checkov(cls, severity: str | None) -> Severity:
        """Convert Checkov severity string to enum.

        Checkov uses uppercase: CRITICAL, HIGH, MEDIUM, LOW
        """
        if not severity:
            return cls.MEDIUM

        mapping = {
            "CRITICAL": cls.CRITICAL,
            "HIGH": cls.HIGH,
            "MEDIUM": cls.MEDIUM,
            "LOW": cls.LOW,
            "INFO": cls.INFO,
        }
        return mapping.get(severity.upper(), cls.MEDIUM)

    def should_block(self) -> bool:
        """Return True if this severity should block deployment."""
        return self == Severity.CRITICAL

    def should_warn(self) -> bool:
        """Return True if this severity should generate a warning."""
        return self in (Severity.CRITICAL, Severity.HIGH)


@dataclass
class SecurityFinding:
    """A single security finding with severity."""

    check_id: str
    """Unique identifier for the check (e.g., CKV_AWS_1)."""

    check_name: str
    """Human-readable name of the check."""

    severity: Severity
    """Severity level of the finding."""

    resource: str
    """Resource that triggered the finding."""

    file_path: str
    """File containing the resource."""

    line_number: int | None = None
    """Line number in the file."""

    guideline: str = ""
    """Remediation guideline URL."""

    message: str = ""
    """Additional context or message."""

    def to_markdown(self) -> str:
        """Format as markdown for PR summary."""
        icon = "🔴" if self.severity == Severity.CRITICAL else "🟠" if self.severity == Severity.HIGH else "🟡"
        location = f"{self.file_path}"
        if self.line_number:
            location += f":{self.line_number}"

        return f"- {icon} **{self.severity.value.upper()}**: {self.check_name}\n  - Resource: `{self.resource}`\n  - Location: `{location}`"


@dataclass
class TerraformValidationResult:
    """Result from terraform/tofu validate command."""

    valid: bool
    """Whether the configuration is valid."""

    error_count: int = 0
    """Number of errors found."""

    warning_count: int = 0
    """Number of warnings found."""

    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    """Raw diagnostic messages from terraform validate."""

    errors: list[str] = field(default_factory=list)
    """Human-readable error messages."""

    def to_markdown(self) -> str:
        """Format as markdown for PR summary."""
        if self.valid:
            return "✅ **Terraform Validate**: Passed"

        lines = ["❌ **Terraform Validate**: Failed", ""]
        for error in self.errors[:5]:  # Limit to 5 errors
            lines.append(f"- {error}")

        if len(self.errors) > 5:
            lines.append(f"- ... and {len(self.errors) - 5} more errors")

        return "\n".join(lines)


@dataclass
class CheckovValidationResult:
    """Result from Checkov IaC security scan with severity filtering."""

    passed: bool
    """Whether all blocking checks passed."""

    findings: list[SecurityFinding] = field(default_factory=list)
    """List of security findings."""

    passed_count: int = 0
    """Number of checks that passed."""

    failed_count: int = 0
    """Number of checks that failed."""

    skipped_count: int = 0
    """Number of checks that were skipped."""

    @property
    def critical_count(self) -> int:
        """Count of CRITICAL severity findings."""
        return sum(1 for f in self.findings if f.severity == Severity.CRITICAL)

    @property
    def high_count(self) -> int:
        """Count of HIGH severity findings."""
        return sum(1 for f in self.findings if f.severity == Severity.HIGH)

    @property
    def should_block(self) -> bool:
        """True if any CRITICAL findings exist."""
        return self.critical_count > 0

    @property
    def has_warnings(self) -> bool:
        """True if any HIGH findings exist."""
        return self.high_count > 0

    def to_markdown(self) -> str:
        """Format as markdown for PR summary."""
        if not self.findings:
            return f"✅ **Checkov IaC Scan**: {self.passed_count} checks passed"

        status = "❌" if self.should_block else "⚠️"
        lines = [
            f"{status} **Checkov IaC Scan**: {self.failed_count} failed, {self.passed_count} passed",
            "",
        ]

        # Group by severity
        critical = [f for f in self.findings if f.severity == Severity.CRITICAL]
        high = [f for f in self.findings if f.severity == Severity.HIGH]
        other = [f for f in self.findings if f.severity not in (Severity.CRITICAL, Severity.HIGH)]

        if critical:
            lines.append("### 🔴 Critical (Blocking)")
            for f in critical[:5]:
                lines.append(f.to_markdown())
            if len(critical) > 5:
                lines.append(f"- ... and {len(critical) - 5} more critical findings")
            lines.append("")

        if high:
            lines.append("### 🟠 High (Warning)")
            for f in high[:5]:
                lines.append(f.to_markdown())
            if len(high) > 5:
                lines.append(f"- ... and {len(high) - 5} more high findings")
            lines.append("")

        if other and len(lines) < 20:  # Only show others if space permits
            lines.append("### 🟡 Medium/Low")
            for f in other[:3]:
                lines.append(f.to_markdown())
            if len(other) > 3:
                lines.append(f"- ... and {len(other) - 3} more findings")

        return "\n".join(lines)


@dataclass
class ValidationPipelineResult:
    """Complete result from the validation pipeline.

    Includes terraform validate, Checkov, and optional terraform plan.
    """

    terraform_validation: TerraformValidationResult | None = None
    """Result from terraform validate."""

    checkov_result: CheckovValidationResult | None = None
    """Result from Checkov scan."""

    terraform_plan_output: str | None = None
    """Output from terraform plan (optional)."""

    @property
    def should_block(self) -> bool:
        """True if deployment should be blocked.

        Blocked if:
        - terraform validate failed
        - Any CRITICAL Checkov findings
        """
        if self.terraform_validation and not self.terraform_validation.valid:
            return True
        return bool(self.checkov_result and self.checkov_result.should_block)

    @property
    def has_warnings(self) -> bool:
        """True if there are HIGH severity warnings."""
        return bool(self.checkov_result and self.checkov_result.has_warnings)

    @property
    def is_valid(self) -> bool:
        """True if terraform validate passed."""
        return self.terraform_validation is not None and self.terraform_validation.valid

    def to_pr_summary(self) -> str:
        """Generate markdown summary for PR comment.

        Returns:
            Formatted markdown string for GitHub PR comment.
        """
        lines = ["## 🔒 Security Validation Results", ""]

        # Overall status
        if self.should_block:
            lines.append("### ❌ Deployment Blocked")
            lines.append("")
            lines.append("Critical issues must be resolved before merging.")
        elif self.has_warnings:
            lines.append("### ⚠️ Warnings Found")
            lines.append("")
            lines.append("High-severity issues were found. Review recommended before merging.")
        else:
            lines.append("### ✅ All Checks Passed")

        lines.append("")
        lines.append("---")
        lines.append("")

        # Terraform validate section
        if self.terraform_validation:
            lines.append(self.terraform_validation.to_markdown())
            lines.append("")

        # Checkov section
        if self.checkov_result:
            lines.append(self.checkov_result.to_markdown())
            lines.append("")

        # Footer
        lines.append("---")
        lines.append("*Generated by FullRestore Security Pipeline*")

        return "\n".join(lines)


# =============================================================================
# Enhanced Validators
# =============================================================================


class TerraformValidator:
    """Validates Terraform/OpenTofu configurations using tofu validate.

    Note: Uses asyncio.create_subprocess_exec (array form) to prevent shell injection.
    This is the Python equivalent of Node's execFile vs exec.
    """

    def __init__(self, command: str = "tofu") -> None:
        """Initialize the validator.

        Args:
            command: Command to use (tofu or terraform)
        """
        self.command = command

    async def validate(self, directory: str) -> TerraformValidationResult:
        """Run terraform validate on a directory.

        Args:
            directory: Path to directory containing Terraform files.

        Returns:
            TerraformValidationResult with validation status.
        """
        try:
            # First run terraform init (required before validate)
            # Using create_subprocess_exec (array form) prevents shell injection
            init_process = await asyncio.create_subprocess_exec(
                self.command,
                "init",
                "-backend=false",  # Skip backend init
                "-input=false",
                cwd=directory,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await init_process.communicate()

            # Now run validate
            process = await asyncio.create_subprocess_exec(
                self.command,
                "validate",
                "-json",
                cwd=directory,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await process.communicate()

            # Parse JSON output
            try:
                result = json.loads(stdout.decode()) if stdout else {}
            except json.JSONDecodeError:
                return TerraformValidationResult(
                    valid=False,
                    error_count=1,
                    errors=[f"Failed to parse validation output: {stderr.decode()[:200]}"],
                )

            # Extract diagnostics
            diagnostics = result.get("diagnostics", [])
            errors = []
            warnings = []

            for diag in diagnostics:
                severity = diag.get("severity", "error")
                summary = diag.get("summary", "Unknown error")
                detail = diag.get("detail", "")

                location = ""
                if "range" in diag:
                    range_info = diag["range"]
                    filename = range_info.get("filename", "")
                    start = range_info.get("start", {})
                    line = start.get("line", 0)
                    if filename:
                        location = f" ({filename}:{line})"

                msg = f"{summary}{location}"
                if detail:
                    msg += f": {detail[:100]}"

                if severity == "error":
                    errors.append(msg)
                else:
                    warnings.append(msg)

            return TerraformValidationResult(
                valid=result.get("valid", False),
                error_count=len(errors),
                warning_count=len(warnings),
                diagnostics=diagnostics,
                errors=errors,
            )

        except FileNotFoundError:
            return TerraformValidationResult(
                valid=False,
                error_count=1,
                errors=[f"{self.command} command not found - ensure OpenTofu/Terraform is installed"],
            )
        except Exception as e:
            logger.exception("Terraform validation error")
            return TerraformValidationResult(
                valid=False,
                error_count=1,
                errors=[f"Validation error: {e!s}"],
            )


class EnhancedCheckovScanner:
    """Checkov scanner with severity filtering.

    Note: Uses asyncio.create_subprocess_exec (array form) to prevent shell injection.
    """

    # Severity mapping for Checkov check IDs
    # CRITICAL: Data exposure, authentication bypass, injection vulnerabilities
    # HIGH: Security misconfigurations, missing encryption
    SEVERITY_OVERRIDES: ClassVar[dict[str, Severity]] = {
        # Critical - Data exposure and authentication
        "CKV_AWS_19": Severity.CRITICAL,  # S3 bucket encryption
        "CKV_AWS_20": Severity.CRITICAL,  # S3 bucket public access
        "CKV_AWS_21": Severity.CRITICAL,  # S3 bucket versioning
        "CKV_AWS_45": Severity.CRITICAL,  # Lambda function IAM
        "CKV_AWS_50": Severity.CRITICAL,  # X-Ray tracing
        # High - Security misconfigurations
        "CKV_AWS_18": Severity.HIGH,  # S3 access logging
        "CKV_AWS_23": Severity.HIGH,  # Security group description
    }

    def __init__(self, command: str = "checkov") -> None:
        """Initialize the scanner.

        Args:
            command: Command to use for checkov
        """
        self.command = command

    async def scan(self, directory: str) -> CheckovValidationResult:
        """Scan a directory with Checkov.

        Args:
            directory: Path to directory containing IaC files.

        Returns:
            CheckovValidationResult with severity-filtered findings.
        """
        try:
            # Using create_subprocess_exec (array form) prevents shell injection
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
                return CheckovValidationResult(
                    passed=False,
                    findings=[
                        SecurityFinding(
                            check_id="CHECKOV_ERROR",
                            check_name="Checkov scan error",
                            severity=Severity.CRITICAL,
                            resource="scan",
                            file_path="",
                            message=error_msg,
                        )
                    ],
                )

            # Parse JSON output
            try:
                results = json.loads(stdout.decode()) if stdout else {}
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse checkov output: {e}")
                return CheckovValidationResult(passed=False)

            # Extract findings with severity
            findings: list[SecurityFinding] = []
            results_section = results.get("results", {})
            failed_checks = results_section.get("failed_checks", [])

            for check in failed_checks:
                check_id = check.get("check_id", "unknown")

                # Determine severity (use override or Checkov's severity)
                severity = self.SEVERITY_OVERRIDES.get(
                    check_id,
                    Severity.from_checkov(check.get("severity")),
                )

                findings.append(
                    SecurityFinding(
                        check_id=check_id,
                        check_name=check.get("check_name", ""),
                        severity=severity,
                        resource=check.get("resource", ""),
                        file_path=check.get("file_path", ""),
                        line_number=check.get("file_line_range", [None])[0],
                        guideline=check.get("guideline", ""),
                    )
                )

            passed_count = results.get("passed", 0)
            failed_count = results.get("failed", len(findings))
            skipped_count = results.get("skipped", 0)

            # Passed = no CRITICAL findings (HIGH is warning only)
            has_critical = any(f.severity == Severity.CRITICAL for f in findings)

            return CheckovValidationResult(
                passed=not has_critical,
                findings=findings,
                passed_count=passed_count,
                failed_count=failed_count,
                skipped_count=skipped_count,
            )

        except FileNotFoundError:
            return CheckovValidationResult(
                passed=False,
                findings=[
                    SecurityFinding(
                        check_id="CHECKOV_NOT_FOUND",
                        check_name="Checkov not installed",
                        severity=Severity.CRITICAL,
                        resource="system",
                        file_path="",
                        message="checkov command not found - ensure it is installed",
                    )
                ],
            )
        except Exception as e:
            logger.exception("Checkov scan error")
            return CheckovValidationResult(
                passed=False,
                findings=[
                    SecurityFinding(
                        check_id="CHECKOV_ERROR",
                        check_name="Unexpected error",
                        severity=Severity.CRITICAL,
                        resource="scan",
                        file_path="",
                        message=str(e),
                    )
                ],
            )


class ValidationPipeline:
    """Orchestrates Terraform validation and security scanning."""

    def __init__(
        self,
        terraform_command: str = "tofu",
        checkov_command: str = "checkov",
    ) -> None:
        """Initialize the validation pipeline.

        Args:
            terraform_command: Command for terraform/tofu
            checkov_command: Command for checkov
        """
        self.terraform_validator = TerraformValidator(terraform_command)
        self.checkov_scanner = EnhancedCheckovScanner(checkov_command)

    async def validate(
        self,
        terraform_output: TerraformOutput,
        run_plan: bool = False,
    ) -> ValidationPipelineResult:
        """Run full validation pipeline on Terraform output.

        Args:
            terraform_output: TerraformOutput from generation agent
            run_plan: Whether to run terraform plan (requires provider creds)

        Returns:
            ValidationPipelineResult with all validation results.
        """
        result = ValidationPipelineResult()

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)

            # Write Terraform files
            for filename, content in terraform_output.to_file_dict().items():
                if content:  # Only write non-empty files
                    filepath = tmppath / filename
                    filepath.write_text(content)

            # Step 1: terraform validate
            logger.info("Running terraform validate...")
            result.terraform_validation = await self.terraform_validator.validate(str(tmppath))

            if not result.terraform_validation.valid:
                logger.warning("Terraform validation failed, skipping Checkov")
                return result

            # Step 2: Checkov scan
            logger.info("Running Checkov scan...")
            result.checkov_result = await self.checkov_scanner.scan(str(tmppath))

            # Step 3: Optional terraform plan (TODO: Implement when provider creds available)

        return result

    async def validate_files(
        self,
        terraform_files: dict[str, str],
    ) -> ValidationPipelineResult:
        """Validate raw Terraform files (dict format).

        Args:
            terraform_files: Dict of filename -> content

        Returns:
            ValidationPipelineResult with all validation results.
        """
        result = ValidationPipelineResult()

        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)

            # Write Terraform files
            for filename, content in terraform_files.items():
                if content:
                    filepath = tmppath / filename
                    filepath.write_text(content)

            # Run validations
            result.terraform_validation = await self.terraform_validator.validate(str(tmppath))

            if result.terraform_validation.valid:
                result.checkov_result = await self.checkov_scanner.scan(str(tmppath))

        return result


# =============================================================================
# Singleton for Enhanced Validation Pipeline
# =============================================================================

_validation_pipeline: ValidationPipeline | None = None


def get_validation_pipeline() -> ValidationPipeline:
    """Get singleton validation pipeline instance."""
    global _validation_pipeline
    if _validation_pipeline is None:
        _validation_pipeline = ValidationPipeline()
    return _validation_pipeline


@dataclass
class SecurityPipelineResult:
    """Result of running the full security pipeline."""

    passed: bool
    """Whether all blocking scans passed."""

    blocking_failures: list[str] = field(default_factory=list)
    """List of scanner names that blocked the deployment."""

    gitleaks_result: SecurityResult | None = None
    trivy_result: SecurityResult | None = None
    checkov_result: SecurityResult | None = None
    opa_result: SecurityResult | None = None
    sbom_result: SBOMResult | None = None

    message: str = ""
    """Human-readable summary."""


class SecurityPipeline:
    """Orchestrates security scans for the deployment pipeline."""

    def __init__(self) -> None:
        self.gitleaks = GitleaksScanner()
        self.trivy = TrivyScanner(severity_threshold="CRITICAL")
        self.checkov = CheckovScanner()
        self.opa = OPAEvaluator()
        self.sbom = SBOMGenerator()

    async def run_full_scan(
        self,
        repo_path: str | None = None,
        terraform_files: dict[str, str] | None = None,
        deployment_intent: dict[str, Any] | None = None,
        deployment_id: str | None = None,
    ) -> SecurityPipelineResult:
        """
        Run full security pipeline.

        Gate sequence:
        1. gitleaks - BLOCK if secrets found (requires repo_path)
        2. trivy - BLOCK if critical CVEs (requires repo_path)
        3. checkov - BLOCK if IaC violations (requires terraform_files)
        4. OPA - BLOCK if policy violations (requires deployment_intent)
        5. syft - ALWAYS generate SBOM (non-blocking, requires repo_path)

        Args:
            repo_path: Path to the cloned repository (for gitleaks, trivy, sbom)
            terraform_files: Dict of terraform filename -> content (for checkov)
            deployment_intent: DeploymentIntent dict (for OPA)
            deployment_id: Deployment ID for logging

        Returns:
            SecurityPipelineResult with all scan results
        """
        result = SecurityPipelineResult(passed=True)
        blocking_failures = []

        # Gate 1: Gitleaks - secret detection
        if repo_path:
            logger.info(f"[{deployment_id}] Running gitleaks scan...")
            result.gitleaks_result = await self.gitleaks.scan(repo_path)
            if not result.gitleaks_result.passed and result.gitleaks_result.should_block:
                blocking_failures.append("gitleaks")
                logger.warning(f"[{deployment_id}] Gitleaks BLOCKED: {result.gitleaks_result.message}")

        # Gate 2: Trivy - vulnerability scan
        if repo_path:
            logger.info(f"[{deployment_id}] Running trivy scan...")
            result.trivy_result = await self.trivy.scan_fs(repo_path)
            if not result.trivy_result.passed and result.trivy_result.should_block:
                blocking_failures.append("trivy")
                logger.warning(f"[{deployment_id}] Trivy BLOCKED: {result.trivy_result.message}")

        # Gate 3: Checkov - IaC security
        if terraform_files:
            logger.info(f"[{deployment_id}] Running checkov scan...")
            result.checkov_result = await self._scan_terraform_files(terraform_files)
            if not result.checkov_result.passed and result.checkov_result.should_block:
                blocking_failures.append("checkov")
                logger.warning(f"[{deployment_id}] Checkov BLOCKED: {result.checkov_result.message}")

        # Gate 4: OPA - policy evaluation
        if deployment_intent:
            logger.info(f"[{deployment_id}] Running OPA policy evaluation...")
            result.opa_result = await self.opa.evaluate({"deployment": deployment_intent})
            if not result.opa_result.passed and result.opa_result.should_block:
                blocking_failures.append("opa")
                logger.warning(f"[{deployment_id}] OPA BLOCKED: {result.opa_result.message}")

        # Gate 5: SBOM generation (non-blocking)
        if repo_path:
            logger.info(f"[{deployment_id}] Generating SBOM...")
            result.sbom_result = await self.sbom.generate(repo_path)
            if not result.sbom_result.success:
                logger.warning(f"[{deployment_id}] SBOM generation failed (non-blocking): {result.sbom_result.message}")
            else:
                logger.info(f"[{deployment_id}] SBOM generated: {result.sbom_result.message}")

        # Determine overall result
        result.blocking_failures = blocking_failures
        result.passed = len(blocking_failures) == 0

        if result.passed:
            result.message = "All security scans passed"
        else:
            result.message = f"Security blocked by: {', '.join(blocking_failures)}"

        logger.info(
            f"[{deployment_id}] Security pipeline complete: "
            f"{'PASSED' if result.passed else 'BLOCKED'} - {result.message}"
        )

        return result

    async def _scan_terraform_files(self, terraform_files: dict[str, str]) -> SecurityResult:
        """
        Write terraform files to temp directory and scan with checkov.

        Args:
            terraform_files: Dict of filename -> content

        Returns:
            SecurityResult from checkov scan
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)

            # Write terraform files
            for filename, content in terraform_files.items():
                filepath = tmppath / filename
                filepath.write_text(content)

            # Run checkov
            return await self.checkov.scan(str(tmppath))

    async def run_iac_only(
        self, terraform_files: dict[str, str], deployment_intent: dict[str, Any]
    ) -> SecurityPipelineResult:
        """
        Run only IaC-related scans (checkov + OPA).

        Useful when you don't have access to the repo but have synthesized Terraform.

        Args:
            terraform_files: Dict of terraform filename -> content
            deployment_intent: DeploymentIntent dict

        Returns:
            SecurityPipelineResult
        """
        return await self.run_full_scan(
            repo_path=None,
            terraform_files=terraform_files,
            deployment_intent=deployment_intent,
        )


# Singleton instance
_security_pipeline: SecurityPipeline | None = None


def get_security_pipeline() -> SecurityPipeline:
    """Get singleton security pipeline instance."""
    global _security_pipeline
    if _security_pipeline is None:
        _security_pipeline = SecurityPipeline()
    return _security_pipeline
