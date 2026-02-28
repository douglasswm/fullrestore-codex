"""Tests for GitOps deployment workflow.

T200 [GitOps] - Tests that deploy_task creates PR instead of direct apply.
"""

from dataclasses import dataclass
from unittest.mock import AsyncMock, patch

import pytest

from src.models.cloud_provider import CloudProvider
from src.models.deployment import DeploymentStatus


@dataclass
class MockGitOpsDeployment:
    """Mock GitOps deployment result."""

    deployment_id: str
    repo_full_name: str
    branch_name: str
    pull_request_number: int
    pull_request_url: str
    terraform_path: str
    status: str


@dataclass
class MockDeploymentIntent:
    """Mock deployment intent."""

    def model_dump(self):
        return {
            "version": "1.0",
            "project_type": "python",
            "cloud_provider": "digitalocean",
            "region": "nyc1",
        }


class TestGitOpsDeployment:
    """Test that deploy_task creates PR instead of direct apply."""

    @pytest.fixture
    def mock_gitops_result(self):
        """Create mock GitOps deployment result."""
        return MockGitOpsDeployment(
            deployment_id="test-deploy-123",
            repo_full_name="owner/repo",
            branch_name="fullrestore/deploy-abc123-20260128-120000",
            pull_request_number=42,
            pull_request_url="https://github.com/owner/repo/pull/42",
            terraform_path="terraform/fullrestore/test-deploy-123",
            status="pending_review",
        )

    @pytest.fixture
    def mock_terraform_files(self):
        """Create mock Terraform files."""
        return {
            "main.tf": "# main terraform",
            "variables.tf": "# variables",
            "outputs.tf": "# outputs",
        }

    @staticmethod
    def _setup_deploy_mocks(
        mock_log_service,
        mock_execution_service,
        mock_deployment_service,
        mock_gitops_service,
        mock_decrypt,
        gitops_result,
        terraform_files=None,
    ):
        """Wire up the common mock return values shared by all deploy_task tests."""
        mock_decrypt.return_value = {"do_token": "test-token"}
        mock_log_service.log = AsyncMock()
        mock_execution_service.generate_configuration = AsyncMock(
            return_value=(MockDeploymentIntent(), terraform_files or {"main.tf": "#"}, None)
        )
        mock_gitops_service.create_deployment_pr = AsyncMock(return_value=gitops_result)
        mock_deployment_service.update_gitops_fields = AsyncMock()
        mock_deployment_service.update_deployment_status = AsyncMock()
        mock_deployment_service.update_security_scan = AsyncMock()
        mock_execution_service.run_security_scans_for_pr = AsyncMock(return_value=None)

    @staticmethod
    def _run_deploy_task(task_id, **overrides):
        """Call deploy_task.__wrapped__ with standard arguments, allowing overrides."""
        from src.workers.deployment_worker import deploy_task

        deploy_task.request.id = task_id

        defaults = {
            "user_id": "user-123",
            "repository_url": "owner/repo",
            "access_token": "github-token",
            "provider": "digitalocean",
            "provider_credentials": "encrypted-creds",
        }
        defaults.update(overrides)
        return deploy_task.__wrapped__(**defaults)

    @patch("src.workers.deployment_worker.decrypt_credentials")
    @patch("src.workers.deployment_worker.gitops_service")
    @patch("src.workers.deployment_worker.deployment_service")
    @patch("src.workers.deployment_worker.execution_service")
    @patch("src.workers.deployment_worker.log_service")
    def test_deploy_creates_pr(
        self,
        mock_log_service,
        mock_execution_service,
        mock_deployment_service,
        mock_gitops_service,
        mock_decrypt,
        mock_gitops_result,
        mock_terraform_files,
    ):
        """Deploy should create a PR, not apply directly."""
        self._setup_deploy_mocks(
            mock_log_service,
            mock_execution_service,
            mock_deployment_service,
            mock_gitops_service,
            mock_decrypt,
            mock_gitops_result,
            terraform_files=mock_terraform_files,
        )

        result = self._run_deploy_task("task-123", provider=CloudProvider.DIGITALOCEAN)

        mock_gitops_service.create_deployment_pr.assert_called_once()
        assert result["status"] == "pending_review"
        assert result["pull_request_url"] == "https://github.com/owner/repo/pull/42"
        assert result["pull_request_number"] == 42

    @patch("src.workers.deployment_worker.decrypt_credentials")
    @patch("src.workers.deployment_worker.gitops_service")
    @patch("src.workers.deployment_worker.deployment_service")
    @patch("src.workers.deployment_worker.execution_service")
    @patch("src.workers.deployment_worker.log_service")
    def test_deploy_does_not_call_direct_apply(
        self,
        mock_log_service,
        mock_execution_service,
        mock_deployment_service,
        mock_gitops_service,
        mock_decrypt,
        mock_gitops_result,
    ):
        """Deploy should NOT call execution_service.deploy() directly."""
        self._setup_deploy_mocks(
            mock_log_service,
            mock_execution_service,
            mock_deployment_service,
            mock_gitops_service,
            mock_decrypt,
            mock_gitops_result,
        )
        mock_execution_service.deploy = AsyncMock()  # Should NOT be called

        self._run_deploy_task("task-456")

        mock_execution_service.deploy.assert_not_called()

    @patch("src.workers.deployment_worker.decrypt_credentials")
    @patch("src.workers.deployment_worker.gitops_service")
    @patch("src.workers.deployment_worker.deployment_service")
    @patch("src.workers.deployment_worker.execution_service")
    @patch("src.workers.deployment_worker.log_service")
    def test_deploy_updates_gitops_fields(
        self,
        mock_log_service,
        mock_execution_service,
        mock_deployment_service,
        mock_gitops_service,
        mock_decrypt,
        mock_gitops_result,
    ):
        """Deploy should update GitOps fields in the deployment record."""
        self._setup_deploy_mocks(
            mock_log_service,
            mock_execution_service,
            mock_deployment_service,
            mock_gitops_service,
            mock_decrypt,
            mock_gitops_result,
        )

        self._run_deploy_task("task-789")

        mock_deployment_service.update_gitops_fields.assert_called_once()
        call_kwargs = mock_deployment_service.update_gitops_fields.call_args[1]
        assert call_kwargs["use_gitops"] is True
        assert call_kwargs["gitops_branch"] == mock_gitops_result.branch_name
        assert call_kwargs["pull_request_number"] == 42
        assert call_kwargs["pull_request_url"] == "https://github.com/owner/repo/pull/42"
        assert call_kwargs["pull_request_status"] == "open"

    @patch("src.workers.deployment_worker.decrypt_credentials")
    @patch("src.workers.deployment_worker.gitops_service")
    @patch("src.workers.deployment_worker.deployment_service")
    @patch("src.workers.deployment_worker.execution_service")
    @patch("src.workers.deployment_worker.log_service")
    def test_deploy_sets_pending_review_status(
        self,
        mock_log_service,
        mock_execution_service,
        mock_deployment_service,
        mock_gitops_service,
        mock_decrypt,
        mock_gitops_result,
    ):
        """Deploy should set deployment status to PENDING_REVIEW."""
        self._setup_deploy_mocks(
            mock_log_service,
            mock_execution_service,
            mock_deployment_service,
            mock_gitops_service,
            mock_decrypt,
            mock_gitops_result,
        )

        self._run_deploy_task("task-abc")

        mock_deployment_service.update_deployment_status.assert_called_once()
        call_kwargs = mock_deployment_service.update_deployment_status.call_args[1]
        assert call_kwargs["status"] == DeploymentStatus.PENDING_REVIEW

    @patch("src.workers.deployment_worker.decrypt_credentials")
    @patch("src.workers.deployment_worker.gitops_service")
    @patch("src.workers.deployment_worker.deployment_service")
    @patch("src.workers.deployment_worker.execution_service")
    @patch("src.workers.deployment_worker.log_service")
    def test_deploy_uses_target_repo_when_provided(
        self,
        mock_log_service,
        mock_execution_service,
        mock_deployment_service,
        mock_gitops_service,
        mock_decrypt,
        mock_gitops_result,
    ):
        """Deploy should use target_repo for PR when provided."""
        self._setup_deploy_mocks(
            mock_log_service,
            mock_execution_service,
            mock_deployment_service,
            mock_gitops_service,
            mock_decrypt,
            mock_gitops_result,
        )

        self._run_deploy_task(
            "task-target",
            repository_url="owner/source-repo",
            target_repo="owner/infra-repo",
        )

        call_kwargs = mock_gitops_service.create_deployment_pr.call_args[1]
        assert call_kwargs["repo_full_name"] == "owner/infra-repo"


class TestDeploymentStatusPendingReview:
    """Test that PENDING_REVIEW status exists and is valid."""

    def test_pending_review_status_exists(self):
        """PENDING_REVIEW status should exist in DeploymentStatus enum."""
        assert hasattr(DeploymentStatus, "PENDING_REVIEW")
        assert DeploymentStatus.PENDING_REVIEW.value == "pending_review"

    def test_pending_review_is_string_enum(self):
        """PENDING_REVIEW should be a string enum value."""
        assert isinstance(DeploymentStatus.PENDING_REVIEW.value, str)
