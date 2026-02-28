"""
Unit tests for self-correction service.
T200 Phase 3 - Self-correcting AI for Terraform failures.
"""

from unittest.mock import AsyncMock, patch

import pytest

from src.models.plan_correction import ErrorCategory, PlanCorrectionResult
from src.services.self_correction_service import SelfCorrectionService


class TestSanitizePlanOutput:
    """Test plan output sanitization."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return SelfCorrectionService()

    def test_removes_ansi_codes(self, service):
        """Strips ANSI escape codes from output."""
        input_text = "\x1b[31mError:\x1b[0m Something failed"
        result = service._sanitize_plan_output(input_text)

        assert "\x1b[" not in result
        assert "Error:" in result

    def test_removes_html_tags(self, service):
        """Strips HTML-like tags from output."""
        input_text = "Error: <script>alert('xss')</script> happened"
        result = service._sanitize_plan_output(input_text)

        assert "<script>" not in result
        assert "happened" in result

    def test_scrubs_api_keys(self, service):
        """Redacts API key patterns."""
        input_text = "Error: api_key=sk-1234567890abcdef"
        result = service._sanitize_plan_output(input_text)

        assert "sk-1234567890abcdef" not in result
        assert "REDACTED" in result

    def test_scrubs_github_tokens(self, service):
        """Redacts GitHub token patterns."""
        input_text = "Token: ghp_1234567890abcdefghijklmnopqrstuvwxyz"
        result = service._sanitize_plan_output(input_text)

        assert "ghp_1234567890" not in result
        # Verify it was redacted (actual replacement string may vary)
        assert "***" in result or "REDACTED" in result

    def test_scrubs_digitalocean_tokens(self, service):
        """Redacts DigitalOcean token patterns."""
        input_text = "DO Token: dop_v1_" + "a" * 64
        result = service._sanitize_plan_output(input_text)

        assert "dop_v1_aaaa" not in result
        # Verify it was redacted
        assert "***" in result or "REDACTED" in result

    def test_truncates_long_output(self, service):
        """Truncates output exceeding max length."""
        long_input = "x" * 20000
        result = service._sanitize_plan_output(long_input)

        assert len(result) <= service.MAX_PLAN_OUTPUT_LENGTH + 20  # Allow for truncation message
        assert "truncated" in result


class TestMaxAttemptsLimit:
    """Test correction attempt limits."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return SelfCorrectionService()

    @pytest.mark.asyncio
    async def test_stops_after_max_attempts(self, service):
        """Returns False when max attempts exceeded."""
        result = await service.handle_plan_failure(
            deployment_id="test-123",
            plan_output="Error",
            current_terraform={},
            repo_full_name="owner/repo",
            branch_name="fix-branch",
            access_token="token",
            attempt=4,  # Over MAX_CORRECTION_ATTEMPTS (3)
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_allows_within_limit(self, service):
        """Proceeds when within attempt limit."""
        with patch.object(service, "analyze_plan_failure") as mock_analyze:
            mock_analyze.return_value = PlanCorrectionResult(
                can_fix=False,
                error_category=ErrorCategory.UNKNOWN,
                reason="Cannot fix",
                confidence=0.0,
            )

            await service.handle_plan_failure(
                deployment_id="test-123",
                plan_output="Error",
                current_terraform={},
                repo_full_name="owner/repo",
                branch_name="fix-branch",
                access_token="token",
                attempt=1,
            )

        # Should have called analyze even if it can't fix
        mock_analyze.assert_called_once()


class TestUnfixableCategoriesRejected:
    """Test that unfixable error categories are rejected."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return SelfCorrectionService()

    @pytest.mark.asyncio
    async def test_rejects_provider_auth_errors(self, service):
        """Does not attempt fix for auth errors."""
        with patch.object(service, "analyze_plan_failure") as mock_analyze:
            mock_analyze.return_value = PlanCorrectionResult(
                can_fix=True,  # AI says it can fix
                error_category=ErrorCategory.PROVIDER_AUTH,  # But it's auth error
                reason="Auth failed",
                fixed_terraform={"main.tf": "fixed"},
                confidence=0.9,
            )

            with patch("src.services.gitops_service.gitops_service") as mock_gitops:
                mock_gitops.push_fix_commit = AsyncMock()

                result = await service.handle_plan_failure(
                    deployment_id="test-123",
                    plan_output="Auth error",
                    current_terraform={},
                    repo_full_name="owner/repo",
                    branch_name="fix-branch",
                    access_token="token",
                    attempt=1,
                )

        # Should not push fix for auth errors
        assert result is False

    @pytest.mark.asyncio
    async def test_rejects_permission_denied(self, service):
        """Does not attempt fix for permission errors."""
        with patch.object(service, "analyze_plan_failure") as mock_analyze:
            mock_analyze.return_value = PlanCorrectionResult(
                can_fix=True,
                error_category=ErrorCategory.PERMISSION_DENIED,
                reason="Permission denied",
                fixed_terraform={"main.tf": "fixed"},
                confidence=0.9,
            )

            result = await service.handle_plan_failure(
                deployment_id="test-123",
                plan_output="Permission denied",
                current_terraform={},
                repo_full_name="owner/repo",
                branch_name="fix-branch",
                access_token="token",
                attempt=1,
            )

        assert result is False


class TestLowConfidenceRejected:
    """Test that low confidence fixes are rejected."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return SelfCorrectionService()

    @pytest.mark.asyncio
    async def test_rejects_low_confidence_fix(self, service):
        """Does not apply fix with confidence below threshold."""
        with patch.object(service, "analyze_plan_failure") as mock_analyze:
            mock_analyze.return_value = PlanCorrectionResult(
                can_fix=True,
                error_category=ErrorCategory.RESOURCE_CONFIG,
                reason="Maybe this will work",
                fixed_terraform={"main.tf": "maybe fixed"},
                confidence=0.5,  # Below 0.7 threshold
            )

            result = await service.handle_plan_failure(
                deployment_id="test-123",
                plan_output="Error",
                current_terraform={},
                repo_full_name="owner/repo",
                branch_name="fix-branch",
                access_token="token",
                attempt=1,
            )

        assert result is False

    @pytest.mark.asyncio
    async def test_accepts_high_confidence_fix(self, service):
        """Applies fix with confidence above threshold."""
        with patch.object(service, "analyze_plan_failure") as mock_analyze:
            mock_analyze.return_value = PlanCorrectionResult(
                can_fix=True,
                error_category=ErrorCategory.RESOURCE_CONFIG,
                reason="Definitely this will work",
                fixed_terraform={"main.tf": "fixed content"},
                fix_description="Fixed the issue",
                confidence=0.85,  # Above 0.7 threshold
            )

            # Patch where it's imported in self_correction_service module
            with patch("src.services.self_correction_service.gitops_service") as mock_gitops:
                mock_gitops.push_fix_commit = AsyncMock()

                result = await service.handle_plan_failure(
                    deployment_id="test-123",
                    plan_output="Error",
                    current_terraform={},
                    repo_full_name="owner/repo",
                    branch_name="fix-branch",
                    access_token="token",
                    attempt=1,
                )

        assert result is True
        mock_gitops.push_fix_commit.assert_called_once()


class TestFormatTerraformFiles:
    """Test Terraform file formatting for prompts."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return SelfCorrectionService()

    def test_formats_single_file(self, service):
        """Formats single file correctly."""
        result = service._format_terraform_files({"main.tf": "resource {}"})

        assert "### main.tf" in result
        assert "```hcl" in result
        assert "resource {}" in result

    def test_formats_multiple_files(self, service):
        """Formats multiple files with separators."""
        result = service._format_terraform_files(
            {
                "main.tf": "resource {}",
                "variables.tf": "variable {}",
            }
        )

        assert "### main.tf" in result
        assert "### variables.tf" in result
        assert result.count("```hcl") == 2
