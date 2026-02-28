"""
Unit tests for GitOps service.
T200 Phase 2 - GitOps workflow for PR-based deployments.
"""

from unittest.mock import AsyncMock, patch

import pytest

from src.services.gitops_service import GitOpsService
from src.services.security_pipeline import (
    CheckovValidationResult,
    SecurityFinding,
    Severity,
    TerraformValidationResult,
    ValidationPipelineResult,
)


class TestCreateDeploymentPR:
    """Test creating deployment PRs."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return GitOpsService()

    @pytest.mark.asyncio
    async def test_creates_branch_and_pr(self, service):
        """Creates branch, commits files, and opens PR."""
        with patch("src.services.gitops_service.github_service") as mock_github:
            mock_github.branch_exists = AsyncMock(return_value=False)
            mock_github.create_branch = AsyncMock()
            mock_github.create_or_update_file = AsyncMock()
            mock_github.list_pull_requests = AsyncMock(return_value=[])
            mock_github.create_pull_request = AsyncMock(
                return_value={
                    "number": 42,
                    "html_url": "https://github.com/owner/repo/pull/42",
                }
            )

            result = await service.create_deployment_pr(
                deployment_id="test-deploy-123",
                repo_full_name="owner/repo",
                terraform_files={"main.tf": "resource {}"},
                deployment_name="My App",
                access_token="token",
            )

        assert result.pull_request_number == 42
        assert result.pull_request_url == "https://github.com/owner/repo/pull/42"
        assert result.status == "pending_review"
        mock_github.create_branch.assert_called_once()
        mock_github.create_pull_request.assert_called_once()

    @pytest.mark.asyncio
    async def test_commits_all_terraform_files(self, service):
        """Commits all provided Terraform files."""
        with patch("src.services.gitops_service.github_service") as mock_github:
            mock_github.branch_exists = AsyncMock(return_value=False)
            mock_github.create_branch = AsyncMock()
            mock_github.create_or_update_file = AsyncMock()
            mock_github.list_pull_requests = AsyncMock(return_value=[])
            mock_github.create_pull_request = AsyncMock(return_value={"number": 1, "html_url": "https://example.com"})

            await service.create_deployment_pr(
                deployment_id="deploy-456",
                repo_full_name="owner/repo",
                terraform_files={
                    "main.tf": "resource {}",
                    "variables.tf": "variable {}",
                    "outputs.tf": "output {}",
                },
                deployment_name="Test",
                access_token="token",
            )

        # Should be called once for each file
        assert mock_github.create_or_update_file.call_count == 3

    @pytest.mark.asyncio
    async def test_branch_name_includes_deployment_id(self, service):
        """Branch name includes deployment ID prefix."""
        with patch("src.services.gitops_service.github_service") as mock_github:
            mock_github.branch_exists = AsyncMock(return_value=False)
            mock_github.create_branch = AsyncMock()
            mock_github.create_or_update_file = AsyncMock()
            mock_github.list_pull_requests = AsyncMock(return_value=[])
            mock_github.create_pull_request = AsyncMock(return_value={"number": 1, "html_url": "https://example.com"})

            result = await service.create_deployment_pr(
                deployment_id="abcdef12-3456-7890",
                repo_full_name="owner/repo",
                terraform_files={"main.tf": ""},
                deployment_name="Test",
                access_token="token",
            )

        # Branch should start with prefix and contain short ID
        assert result.branch_name.startswith("fullrestore/deploy-abcdef12")

    @pytest.mark.asyncio
    async def test_reuses_existing_branch_and_pr_on_retry(self, service):
        """Reuses existing branch and PR on retry (idempotency)."""
        with patch("src.services.gitops_service.github_service") as mock_github:
            # Simulate retry: branch and PR already exist
            mock_github.branch_exists = AsyncMock(return_value=True)
            mock_github.get_file_content_with_sha = AsyncMock(return_value={"sha": "existing-sha"})
            mock_github.create_or_update_file = AsyncMock()
            mock_github.list_pull_requests = AsyncMock(
                return_value=[
                    {
                        "number": 99,
                        "html_url": "https://github.com/owner/repo/pull/99",
                    }
                ]
            )

            result = await service.create_deployment_pr(
                deployment_id="retry-test-123",
                repo_full_name="owner/repo",
                terraform_files={"main.tf": "resource {}"},
                deployment_name="My App",
                access_token="token",
            )

        # Should reuse existing PR
        assert result.pull_request_number == 99
        assert result.pull_request_url == "https://github.com/owner/repo/pull/99"
        # Should NOT create a new branch (branch already exists)
        mock_github.create_branch.assert_not_called()
        # Should NOT create a new PR (PR already exists)
        mock_github.create_pull_request.assert_not_called()


class TestApproveAndMerge:
    """Test PR approval and merge."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return GitOpsService()

    @pytest.mark.asyncio
    async def test_merges_pr_with_squash(self, service):
        """Merges PR using squash strategy."""
        with patch("src.services.gitops_service.github_service") as mock_github:
            mock_github.merge_pull_request = AsyncMock(return_value={"sha": "merged123", "merged": True})

            result = await service.approve_and_merge(
                repo_full_name="owner/repo",
                pull_number=42,
                access_token="token",
            )

        assert result["merged"] is True
        mock_github.merge_pull_request.assert_called_once_with(
            repo_full_name="owner/repo",
            pull_number=42,
            commit_title="[FullRestore] Apply deployment #42",
            merge_method="squash",
            access_token="token",
        )


class TestPushFixCommit:
    """Test pushing fix commits."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return GitOpsService()

    @pytest.mark.asyncio
    async def test_updates_existing_file(self, service):
        """Updates file with SHA when it exists."""
        with patch("src.services.gitops_service.github_service") as mock_github:
            mock_github.get_file_content_with_sha = AsyncMock(
                return_value={"sha": "existing-sha-123", "content": "old content"}
            )
            mock_github.create_or_update_file = AsyncMock()

            await service.push_fix_commit(
                repo_full_name="owner/repo",
                branch_name="fix-branch",
                terraform_files={"terraform/main.tf": "fixed content"},
                fix_description="Fixed invalid size",
                access_token="token",
            )

        mock_github.create_or_update_file.assert_called_once()
        call_kwargs = mock_github.create_or_update_file.call_args[1]
        assert call_kwargs["sha"] == "existing-sha-123"

    @pytest.mark.asyncio
    async def test_creates_new_file_when_not_exists(self, service):
        """Creates file without SHA when it doesn't exist."""
        with patch("src.services.gitops_service.github_service") as mock_github:
            mock_github.get_file_content_with_sha = AsyncMock(side_effect=Exception("Not found"))
            mock_github.create_or_update_file = AsyncMock()

            await service.push_fix_commit(
                repo_full_name="owner/repo",
                branch_name="fix-branch",
                terraform_files={"terraform/new.tf": "new content"},
                fix_description="Added new file",
                access_token="token",
            )

        call_kwargs = mock_github.create_or_update_file.call_args[1]
        assert call_kwargs["sha"] is None


class TestGetPRDetails:
    """Test getting PR details."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return GitOpsService()

    @pytest.mark.asyncio
    async def test_returns_pr_files_and_comments(self, service):
        """Returns combined PR data."""
        with patch("src.services.gitops_service.github_service") as mock_github:
            mock_github.get_pull_request = AsyncMock(return_value={"number": 42, "state": "open"})
            mock_github.get_pull_request_files = AsyncMock(return_value=[{"filename": "main.tf"}])
            mock_github.get_pull_request_comments = AsyncMock(return_value=[{"body": "atlantis plan"}])

            result = await service.get_pr_details(
                repo_full_name="owner/repo",
                pull_number=42,
                access_token="token",
            )

        assert result["pr"]["number"] == 42
        assert len(result["files"]) == 1
        assert len(result["comments"]) == 1


class TestPRBodyGeneration:
    """Test PR body generation."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return GitOpsService()

    def test_includes_deployment_id(self, service):
        """PR body includes deployment ID."""
        body = service._generate_pr_body(
            deployment_id="deploy-123",
            deployment_name="My App",
            terraform_files={"main.tf": ""},
        )

        assert "deploy-123" in body

    def test_lists_all_files(self, service):
        """PR body lists all changed files."""
        body = service._generate_pr_body(
            deployment_id="deploy-123",
            deployment_name="My App",
            terraform_files={
                "main.tf": "",
                "variables.tf": "",
                "outputs.tf": "",
            },
        )

        assert "main.tf" in body
        assert "variables.tf" in body
        assert "outputs.tf" in body

    def test_includes_validation_result_when_provided(self, service):
        """PR body includes validation result summary when provided."""
        validation = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=True),
            checkov_result=CheckovValidationResult(passed=True, passed_count=10),
        )

        body = service._generate_pr_body(
            deployment_id="deploy-123",
            deployment_name="My App",
            terraform_files={"main.tf": ""},
            validation_result=validation,
        )

        assert "Security Validation" in body
        assert "All Checks Passed" in body

    def test_includes_ai_reasoning_when_provided(self, service):
        """PR body includes AI reasoning section when provided."""
        body = service._generate_pr_body(
            deployment_id="deploy-123",
            deployment_name="My App",
            terraform_files={"main.tf": ""},
            reasoning="I chose this configuration because it balances cost and performance.",
        )

        assert "AI Reasoning" in body
        assert "chose this configuration" in body
        # Reasoning should be quoted
        assert "> " in body

    def test_includes_cost_estimation_when_provided(self, service):
        """PR body includes cost table when provided."""
        body = service._generate_pr_body(
            deployment_id="deploy-123",
            deployment_name="My App",
            terraform_files={"main.tf": ""},
            estimated_cost={
                "digitalocean_app": 12.0,
                "digitalocean_database": 15.0,
            },
        )

        assert "Estimated Monthly Cost" in body
        assert "$27.00/month" in body  # Total
        assert "digitalocean_app" in body
        assert "$12.00" in body
        assert "digitalocean_database" in body
        assert "$15.00" in body

    def test_includes_validation_badge_when_blocked(self, service):
        """PR body shows blocked status for critical findings."""
        validation = ValidationPipelineResult(
            terraform_validation=TerraformValidationResult(valid=True),
            checkov_result=CheckovValidationResult(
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
            ),
        )

        body = service._generate_pr_body(
            deployment_id="deploy-123",
            deployment_name="My App",
            terraform_files={"main.tf": ""},
            validation_result=validation,
        )

        assert "Deployment Blocked" in body
        assert "CRITICAL" in body

    def test_includes_terraform_path(self, service):
        """PR body includes full terraform path in file list."""
        body = service._generate_pr_body(
            deployment_id="deploy-123",
            deployment_name="My App",
            terraform_files={"main.tf": ""},
        )

        assert "terraform/fullrestore/deploy-123/main.tf" in body

    def test_includes_pending_security_badge_without_validation(self, service):
        """PR body shows pending badge when no validation result."""
        body = service._generate_pr_body(
            deployment_id="deploy-123",
            deployment_name="My App",
            terraform_files={"main.tf": ""},
        )

        assert "security-pending" in body or "Security scan will run" in body


class TestPlanCommentFormatting:
    """Test plan comment formatting helpers."""

    @pytest.fixture
    def service(self):
        """Fresh service instance."""
        return GitOpsService()

    def test_format_plan_comment_strips_ansi_sequences(self, service):
        """Plan/error output in comments should not contain ANSI color codes."""
        comment = service.format_plan_comment(
            deployment_id="deploy-123",
            plan_output="\x1b[31mError:\x1b[0m bad config",
            changes={"add": 0, "change": 0, "destroy": 0},
            success=False,
            error_message="\x1b[31mReference to undeclared input variable\x1b[0m",
        )

        assert "\x1b[" not in comment
        assert "Reference to undeclared input variable" in comment
