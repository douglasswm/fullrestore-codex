"""Tests for GitOps deployment workflow.

T200 [GitOps] - Tests that deploy_task creates PR instead of direct apply.
"""

from dataclasses import dataclass
from unittest.mock import AsyncMock, patch

import pytest

from src.models.cloud_provider import CloudProvider
from src.models.deployment import DeploymentStatus
from src.models.provider import ProviderType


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


class TestProviderNormalization:
    """Test provider normalization helper used by plan/apply workers."""

    def test_normalize_provider_type_from_string(self):
        """String provider values should be converted to ProviderType."""
        from src.workers.deployment_worker import _normalize_provider_type

        provider_type = _normalize_provider_type("digitalocean")
        assert provider_type == ProviderType.DIGITALOCEAN

    def test_normalize_provider_type_passes_through_enum(self):
        """ProviderType inputs should pass through unchanged."""
        from src.workers.deployment_worker import _normalize_provider_type

        provider_type = _normalize_provider_type(ProviderType.CLOUDFLARE)
        assert provider_type == ProviderType.CLOUDFLARE


class TestPlanTaskTerraformFiles:
    """Tests for plan task Terraform file loading behavior."""

    @patch("src.sandbox.docker_runtime.docker_runtime")
    @patch("src.services.gitops_service.gitops_service")
    @patch("src.services.provider_service.provider_service")
    @patch("src.services.deployment_service.deployment_service")
    @patch("src.services.github_service.github_service")
    def test_plan_task_fetches_variables_file_when_present(
        self,
        mock_github_service,
        mock_deployment_service,
        mock_provider_service,
        mock_gitops_service,
        mock_docker_runtime,
    ):
        """Plan task should load optional variables.tf from PR branch when available."""
        import base64

        from src.workers.deployment_worker import plan_deployment_task

        deployment_id = "4ae45f89-8124-4ef3-af94-94dff9b58b6f"
        terraform_path = f"terraform/fullrestore/{deployment_id}"

        mock_github_service.get_installation_access_token = AsyncMock(return_value="ghs_test")

        def _file_content_for(path: str) -> dict[str, str]:
            if path.endswith("/main.tf"):
                return {
                    "content": base64.b64encode(
                        b"""
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}
resource "digitalocean_app" "app" { name = var.app_name }
"""
                    ).decode("utf-8")
                }
            if path.endswith("/variables.tf"):
                return {
                    "content": base64.b64encode(b'variable "app_name" { type = string }').decode("utf-8")
                }
            if path.endswith("/provider.tf"):
                return {
                    "content": base64.b64encode(
                        b"""
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}
provider "digitalocean" {}
"""
                    ).decode("utf-8")
                }
            raise Exception("Not found")

        async def _get_file_content_with_sha(**kwargs):
            return _file_content_for(kwargs["file_path"])

        mock_github_service.get_file_content_with_sha = AsyncMock(side_effect=_get_file_content_with_sha)
        mock_provider_service.get_decrypted_credentials = AsyncMock(return_value={"do_token": "token"})
        mock_docker_runtime.execute = AsyncMock(
            return_value=type(
                "SandboxResult",
                (),
                {"success": True, "stdout": "Plan: 0 to add, 0 to change, 0 to destroy", "stderr": "", "outputs": {}},
            )()
        )
        mock_gitops_service.post_plan_result = AsyncMock(return_value={"id": 1})
        mock_deployment_service.update_deployment_status = AsyncMock()
        mock_deployment_service.update_gitops_fields = AsyncMock()

        result = plan_deployment_task.__wrapped__(
            deployment_id=deployment_id,
            pr_number=7,
            repo_full_name="douglasswm/svelte-mine-game",
            installation_id=100611498,
            user_id="user-123",
            provider="digitalocean",
        )

        assert result["success"] is True
        requested_paths = [
            call.kwargs["file_path"] for call in mock_github_service.get_file_content_with_sha.await_args_list
        ]
        assert f"{terraform_path}/main.tf" in requested_paths
        assert f"{terraform_path}/variables.tf" in requested_paths
        execute_kwargs = mock_docker_runtime.execute.await_args.kwargs
        assert "provider.tf" in execute_kwargs["terraform_files"]
        assert "required_providers" not in execute_kwargs["terraform_files"]["provider.tf"]


class TestApplyTaskBranchFallback:
    """Tests for apply task branch fallback and error feedback."""

    @patch("src.sandbox.docker_runtime.docker_runtime")
    @patch("src.services.provider_service.provider_service")
    @patch("src.services.deployment_service.deployment_service")
    @patch("src.services.github_service.github_service")
    def test_apply_falls_back_to_pr_branch_when_main_missing(
        self,
        mock_github_service,
        mock_deployment_service,
        mock_provider_service,
        mock_docker_runtime,
    ):
        """Apply should use deployment branch when files are not yet on main."""
        import base64

        from src.workers.deployment_worker import apply_deployment_task

        deployment_id = "82e39e00-18c6-4307-9fad-02af4d4248d8"
        pr_branch = "fullrestore/deploy-82e39e00"

        mock_github_service.get_installation_access_token = AsyncMock(return_value="ghs_test")

        async def _get_file_content_with_sha(**kwargs):
            branch = kwargs["branch"]
            file_path = kwargs["file_path"]
            if branch == "main":
                raise Exception("404 not found")
            if file_path.endswith("/main.tf"):
                return {"content": base64.b64encode(b'resource "null_resource" "x" {}').decode("utf-8")}
            if file_path.endswith("/variables.tf"):
                return {"content": base64.b64encode(b'variable "x" { type = string }').decode("utf-8")}
            raise Exception("optional missing")

        mock_github_service.get_file_content_with_sha = AsyncMock(side_effect=_get_file_content_with_sha)
        mock_provider_service.get_decrypted_credentials = AsyncMock(return_value={"do_token": "token"})
        mock_docker_runtime.execute = AsyncMock(
            return_value=type(
                "SandboxResult",
                (),
                {"success": True, "stdout": "apply ok", "stderr": "", "outputs": {"live_url": "https://app.example.com"}},
            )()
        )
        mock_github_service.create_issue_comment = AsyncMock(return_value={"id": 1})
        mock_deployment_service.update_deployment_status = AsyncMock()

        result = apply_deployment_task.__wrapped__(
            deployment_id=deployment_id,
            pr_number=8,
            repo_full_name="douglasswm/svelte-mine-game",
            installation_id=100611498,
            user_id="user-123",
            provider="digitalocean",
        )

        assert result["success"] is True
        requested_branches = [call.kwargs["branch"] for call in mock_github_service.get_file_content_with_sha.await_args_list]
        assert "main" in requested_branches
        assert pr_branch in requested_branches

    @patch("src.sandbox.docker_runtime.docker_runtime")
    @patch("src.services.provider_service.provider_service")
    @patch("src.services.deployment_service.deployment_service")
    @patch("src.services.github_service.github_service")
    def test_apply_posts_error_comment_when_files_missing_on_all_branches(
        self,
        mock_github_service,
        mock_deployment_service,
        mock_provider_service,
        mock_docker_runtime,
    ):
        """Apply should provide PR feedback instead of silent failure when files are missing."""
        from src.models.deployment import DeploymentStatus
        from src.workers.deployment_worker import apply_deployment_task

        mock_github_service.get_installation_access_token = AsyncMock(return_value="ghs_test")
        mock_github_service.get_file_content_with_sha = AsyncMock(side_effect=Exception("404 not found"))
        mock_github_service.create_issue_comment = AsyncMock(return_value={"id": 1})
        mock_deployment_service.update_deployment_status = AsyncMock()
        mock_provider_service.get_decrypted_credentials = AsyncMock(return_value={"do_token": "token"})
        mock_docker_runtime.execute = AsyncMock()

        result = apply_deployment_task.__wrapped__(
            deployment_id="82e39e00-18c6-4307-9fad-02af4d4248d8",
            pr_number=8,
            repo_full_name="douglasswm/svelte-mine-game",
            installation_id=100611498,
            user_id="user-123",
            provider="digitalocean",
        )

        assert result["success"] is False
        mock_github_service.create_issue_comment.assert_called_once()
        assert mock_deployment_service.update_deployment_status.call_count == 1
        status_call = mock_deployment_service.update_deployment_status.call_args
        assert status_call.args[1] == DeploymentStatus.FAILED

    @patch("src.sandbox.docker_runtime.docker_runtime")
    @patch("src.services.provider_service.provider_service")
    @patch("src.services.deployment_service.deployment_service")
    @patch("src.services.github_service.github_service")
    def test_apply_failure_comment_strips_ansi(
        self,
        mock_github_service,
        mock_deployment_service,
        mock_provider_service,
        mock_docker_runtime,
    ):
        """Apply failure feedback should not include ANSI escape codes."""
        import base64

        from src.workers.deployment_worker import apply_deployment_task

        mock_github_service.get_installation_access_token = AsyncMock(return_value="ghs_test")

        async def _get_file_content_with_sha(**kwargs):
            if kwargs["file_path"].endswith("/main.tf"):
                return {"content": base64.b64encode(b'resource "null_resource" "x" {}').decode("utf-8")}
            raise Exception("optional missing")

        mock_github_service.get_file_content_with_sha = AsyncMock(side_effect=_get_file_content_with_sha)
        mock_provider_service.get_decrypted_credentials = AsyncMock(return_value={"do_token": "token"})
        mock_docker_runtime.execute = AsyncMock(
            return_value=type(
                "SandboxResult",
                (),
                {
                    "success": False,
                    "stdout": "\x1b[32mstdout\x1b[0m",
                    "stderr": "\x1b[31mBuildJobTerminated\x1b[0m",
                    "outputs": {},
                },
            )()
        )
        mock_github_service.create_issue_comment = AsyncMock(return_value={"id": 1})
        mock_deployment_service.update_deployment_status = AsyncMock()

        result = apply_deployment_task.__wrapped__(
            deployment_id="82e39e00-18c6-4307-9fad-02af4d4248d8",
            pr_number=8,
            repo_full_name="douglasswm/svelte-mine-game",
            installation_id=100611498,
            user_id="user-123",
            provider="digitalocean",
        )

        assert result["success"] is False
        assert "\x1b[" not in (result["error"] or "")
        comment_body = mock_github_service.create_issue_comment.call_args.kwargs["body"]
        assert "\x1b[" not in comment_body
        assert "BuildJobTerminated" in comment_body
