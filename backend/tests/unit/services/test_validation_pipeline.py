"""Unit tests for the enhanced validation pipeline.

Tests the new severity-based filtering and PR summary generation.
"""

from __future__ import annotations

from src.services.security_pipeline import (
    CheckovValidationResult,
    SecurityFinding,
    Severity,
    TerraformValidationResult,
    ValidationPipelineResult,
)


class TestSeverityEnum:
    """Tests for the Severity enum."""

    def test_from_checkov_critical(self) -> None:
        """Test converting Checkov CRITICAL severity."""
        assert Severity.from_checkov("CRITICAL") == Severity.CRITICAL
        assert Severity.from_checkov("critical") == Severity.CRITICAL

    def test_from_checkov_high(self) -> None:
        """Test converting Checkov HIGH severity."""
        assert Severity.from_checkov("HIGH") == Severity.HIGH

    def test_from_checkov_medium(self) -> None:
        """Test converting Checkov MEDIUM severity."""
        assert Severity.from_checkov("MEDIUM") == Severity.MEDIUM

    def test_from_checkov_low(self) -> None:
        """Test converting Checkov LOW severity."""
        assert Severity.from_checkov("LOW") == Severity.LOW

    def test_from_checkov_none_defaults_to_medium(self) -> None:
        """Test that None severity defaults to MEDIUM."""
        assert Severity.from_checkov(None) == Severity.MEDIUM

    def test_from_checkov_unknown_defaults_to_medium(self) -> None:
        """Test that unknown severity defaults to MEDIUM."""
        assert Severity.from_checkov("UNKNOWN") == Severity.MEDIUM

    def test_should_block_critical(self) -> None:
        """Test that CRITICAL should block."""
        assert Severity.CRITICAL.should_block() is True

    def test_should_block_high(self) -> None:
        """Test that HIGH should not block."""
        assert Severity.HIGH.should_block() is False

    def test_should_warn_critical(self) -> None:
        """Test that CRITICAL should warn."""
        assert Severity.CRITICAL.should_warn() is True

    def test_should_warn_high(self) -> None:
        """Test that HIGH should warn."""
        assert Severity.HIGH.should_warn() is True

    def test_should_warn_medium(self) -> None:
        """Test that MEDIUM should not warn."""
        assert Severity.MEDIUM.should_warn() is False


class TestSecurityFinding:
    """Tests for the SecurityFinding dataclass."""

    def test_to_markdown_critical(self) -> None:
        """Test markdown format for critical finding."""
        finding = SecurityFinding(
            check_id="CKV_AWS_20",
            check_name="S3 bucket public access",
            severity=Severity.CRITICAL,
            resource="aws_s3_bucket.my_bucket",
            file_path="main.tf",
            line_number=10,
        )

        markdown = finding.to_markdown()

        assert "🔴" in markdown
        assert "CRITICAL" in markdown
        assert "S3 bucket public access" in markdown
        assert "aws_s3_bucket.my_bucket" in markdown
        assert "main.tf:10" in markdown

    def test_to_markdown_high(self) -> None:
        """Test markdown format for high finding."""
        finding = SecurityFinding(
            check_id="CKV_AWS_18",
            check_name="S3 access logging",
            severity=Severity.HIGH,
            resource="aws_s3_bucket.logs",
            file_path="main.tf",
        )

        markdown = finding.to_markdown()

        assert "🟠" in markdown
        assert "HIGH" in markdown
        assert "S3 access logging" in markdown

    def test_to_markdown_medium(self) -> None:
        """Test markdown format for medium finding."""
        finding = SecurityFinding(
            check_id="CKV_AWS_100",
            check_name="Some check",
            severity=Severity.MEDIUM,
            resource="aws_instance.test",
            file_path="main.tf",
        )

        markdown = finding.to_markdown()

        assert "🟡" in markdown


class TestTerraformValidationResult:
    """Tests for the TerraformValidationResult dataclass."""

    def test_to_markdown_valid(self) -> None:
        """Test markdown for valid configuration."""
        result = TerraformValidationResult(valid=True)

        markdown = result.to_markdown()

        assert "✅" in markdown
        assert "Passed" in markdown

    def test_to_markdown_invalid(self) -> None:
        """Test markdown for invalid configuration."""
        result = TerraformValidationResult(
            valid=False,
            error_count=2,
            errors=["Missing required argument: name", "Unknown attribute: foo"],
        )

        markdown = result.to_markdown()

        assert "❌" in markdown
        assert "Failed" in markdown
        assert "Missing required argument: name" in markdown
        assert "Unknown attribute: foo" in markdown

    def test_to_markdown_truncates_errors(self) -> None:
        """Test that markdown truncates to 5 errors."""
        result = TerraformValidationResult(
            valid=False,
            error_count=7,
            errors=[f"Error {i}" for i in range(7)],
        )

        markdown = result.to_markdown()

        assert "Error 4" in markdown  # 5th error (0-indexed)
        assert "Error 5" not in markdown
        assert "2 more errors" in markdown


class TestCheckovValidationResult:
    """Tests for the CheckovValidationResult dataclass."""

    def test_critical_count(self) -> None:
        """Test counting critical findings."""
        result = CheckovValidationResult(
            passed=False,
            findings=[
                SecurityFinding(
                    check_id="CKV1",
                    check_name="Test",
                    severity=Severity.CRITICAL,
                    resource="r1",
                    file_path="main.tf",
                ),
                SecurityFinding(
                    check_id="CKV2",
                    check_name="Test",
                    severity=Severity.HIGH,
                    resource="r2",
                    file_path="main.tf",
                ),
                SecurityFinding(
                    check_id="CKV3",
                    check_name="Test",
                    severity=Severity.CRITICAL,
                    resource="r3",
                    file_path="main.tf",
                ),
            ],
        )

        assert result.critical_count == 2

    def test_high_count(self) -> None:
        """Test counting high findings."""
        result = CheckovValidationResult(
            passed=False,
            findings=[
                SecurityFinding(
                    check_id="CKV1",
                    check_name="Test",
                    severity=Severity.HIGH,
                    resource="r1",
                    file_path="main.tf",
                ),
                SecurityFinding(
                    check_id="CKV2",
                    check_name="Test",
                    severity=Severity.HIGH,
                    resource="r2",
                    file_path="main.tf",
                ),
            ],
        )

        assert result.high_count == 2

    def test_should_block_on_critical(self) -> None:
        """Test that result blocks on critical findings."""
        result = CheckovValidationResult(
            passed=False,
            findings=[
                SecurityFinding(
                    check_id="CKV1",
                    check_name="Critical issue",
                    severity=Severity.CRITICAL,
                    resource="r1",
                    file_path="main.tf",
                ),
            ],
        )

        assert result.should_block is True

    def test_should_not_block_on_high_only(self) -> None:
        """Test that result does not block on HIGH only findings."""
        result = CheckovValidationResult(
            passed=True,
            findings=[
                SecurityFinding(
                    check_id="CKV1",
                    check_name="High issue",
                    severity=Severity.HIGH,
                    resource="r1",
                    file_path="main.tf",
                ),
            ],
        )

        assert result.should_block is False

    def test_has_warnings_on_high(self) -> None:
        """Test that has_warnings is True for HIGH findings."""
        result = CheckovValidationResult(
            passed=True,
            findings=[
                SecurityFinding(
                    check_id="CKV1",
                    check_name="High issue",
                    severity=Severity.HIGH,
                    resource="r1",
                    file_path="main.tf",
                ),
            ],
        )

        assert result.has_warnings is True

    def test_no_warnings_on_medium_only(self) -> None:
        """Test that has_warnings is False for MEDIUM only."""
        result = CheckovValidationResult(
            passed=True,
            findings=[
                SecurityFinding(
                    check_id="CKV1",
                    check_name="Medium issue",
                    severity=Severity.MEDIUM,
                    resource="r1",
                    file_path="main.tf",
                ),
            ],
        )

        assert result.has_warnings is False

    def test_to_markdown_no_findings(self) -> None:
        """Test markdown when all checks passed."""
        result = CheckovValidationResult(
            passed=True,
            findings=[],
            passed_count=10,
        )

        markdown = result.to_markdown()

        assert "✅" in markdown
        assert "10 checks passed" in markdown

    def test_to_markdown_critical_findings(self) -> None:
        """Test markdown with critical findings."""
        result = CheckovValidationResult(
            passed=False,
            findings=[
                SecurityFinding(
                    check_id="CKV_AWS_20",
                    check_name="S3 public access",
                    severity=Severity.CRITICAL,
                    resource="bucket",
                    file_path="main.tf",
                ),
            ],
            failed_count=1,
            passed_count=5,
        )

        markdown = result.to_markdown()

        assert "❌" in markdown
        assert "Critical (Blocking)" in markdown


class TestValidationPipelineResult:
    """Tests for the ValidationPipelineResult dataclass."""

    def test_should_block_on_terraform_validation_failure(self) -> None:
        """Test that invalid terraform blocks deployment."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(
                valid=False,
                errors=["Syntax error"],
            ),
        )

        assert result.should_block is True

    def test_should_block_on_critical_checkov(self) -> None:
        """Test that critical Checkov findings block deployment."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=True),
            checkov_result=CheckovValidationResult(
                passed=False,
                findings=[
                    SecurityFinding(
                        check_id="CKV1",
                        check_name="Critical",
                        severity=Severity.CRITICAL,
                        resource="r1",
                        file_path="main.tf",
                    ),
                ],
            ),
        )

        assert result.should_block is True

    def test_should_not_block_on_high_only(self) -> None:
        """Test that HIGH findings don't block deployment."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=True),
            checkov_result=CheckovValidationResult(
                passed=True,
                findings=[
                    SecurityFinding(
                        check_id="CKV1",
                        check_name="High",
                        severity=Severity.HIGH,
                        resource="r1",
                        file_path="main.tf",
                    ),
                ],
            ),
        )

        assert result.should_block is False

    def test_has_warnings_on_high(self) -> None:
        """Test that HIGH findings generate warnings."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=True),
            checkov_result=CheckovValidationResult(
                passed=True,
                findings=[
                    SecurityFinding(
                        check_id="CKV1",
                        check_name="High",
                        severity=Severity.HIGH,
                        resource="r1",
                        file_path="main.tf",
                    ),
                ],
            ),
        )

        assert result.has_warnings is True

    def test_is_valid_true(self) -> None:
        """Test is_valid when terraform validation passed."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=True),
        )

        assert result.is_valid is True

    def test_is_valid_false(self) -> None:
        """Test is_valid when terraform validation failed."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=False),
        )

        assert result.is_valid is False

    def test_is_valid_none(self) -> None:
        """Test is_valid when no terraform validation."""
        result = ValidationPipelineResult()

        assert result.is_valid is False

    def test_to_pr_summary_all_passed(self) -> None:
        """Test PR summary when all checks passed."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=True),
            checkov_result=CheckovValidationResult(
                passed=True,
                findings=[],
                passed_count=10,
            ),
        )

        summary = result.to_pr_summary()

        assert "Security Validation Results" in summary
        assert "✅ All Checks Passed" in summary
        assert "Terraform Validate" in summary
        assert "Checkov" in summary
        assert "Generated by FullRestore" in summary

    def test_to_pr_summary_blocked(self) -> None:
        """Test PR summary when deployment blocked."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(
                valid=False,
                errors=["Missing resource name"],
            ),
        )

        summary = result.to_pr_summary()

        assert "❌ Deployment Blocked" in summary
        assert "Critical issues must be resolved" in summary

    def test_to_pr_summary_warnings(self) -> None:
        """Test PR summary when warnings found."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=True),
            checkov_result=CheckovValidationResult(
                passed=True,
                findings=[
                    SecurityFinding(
                        check_id="CKV1",
                        check_name="High issue",
                        severity=Severity.HIGH,
                        resource="r1",
                        file_path="main.tf",
                    ),
                ],
            ),
        )

        summary = result.to_pr_summary()

        assert "⚠️ Warnings Found" in summary
        assert "Review recommended" in summary


class TestValidationPipelineResultIntegration:
    """Integration-style tests for complete scenarios."""

    def test_full_pipeline_success_scenario(self) -> None:
        """Test a complete success scenario."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(
                valid=True,
                error_count=0,
                warning_count=0,
            ),
            checkov_result=CheckovValidationResult(
                passed=True,
                findings=[],
                passed_count=25,
                failed_count=0,
                skipped_count=2,
            ),
        )

        assert result.should_block is False
        assert result.has_warnings is False
        assert result.is_valid is True

        summary = result.to_pr_summary()
        assert "✅" in summary

    def test_full_pipeline_critical_block_scenario(self) -> None:
        """Test a scenario with critical blocking issue."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(
                valid=True,
            ),
            checkov_result=CheckovValidationResult(
                passed=False,
                findings=[
                    SecurityFinding(
                        check_id="CKV_AWS_20",
                        check_name="S3 bucket has public access enabled",
                        severity=Severity.CRITICAL,
                        resource="aws_s3_bucket.public_data",
                        file_path="main.tf",
                        line_number=15,
                        guideline="https://docs.aws.amazon.com/...",
                    ),
                ],
                passed_count=24,
                failed_count=1,
            ),
        )

        assert result.should_block is True
        assert result.is_valid is True

        summary = result.to_pr_summary()
        assert "❌ Deployment Blocked" in summary
        assert "S3 bucket has public access enabled" in summary
        assert "Critical (Blocking)" in summary

    def test_full_pipeline_warning_scenario(self) -> None:
        """Test a scenario with high severity warnings."""
        result = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(
                valid=True,
            ),
            checkov_result=CheckovValidationResult(
                passed=True,
                findings=[
                    SecurityFinding(
                        check_id="CKV_AWS_18",
                        check_name="S3 access logging disabled",
                        severity=Severity.HIGH,
                        resource="aws_s3_bucket.logs",
                        file_path="main.tf",
                        line_number=30,
                    ),
                    SecurityFinding(
                        check_id="CKV_AWS_50",
                        check_name="Missing encryption",
                        severity=Severity.MEDIUM,
                        resource="aws_instance.web",
                        file_path="main.tf",
                        line_number=50,
                    ),
                ],
                passed_count=23,
                failed_count=2,
            ),
        )

        assert result.should_block is False
        assert result.has_warnings is True

        summary = result.to_pr_summary()
        assert "⚠️ Warnings Found" in summary
        assert "S3 access logging disabled" in summary
