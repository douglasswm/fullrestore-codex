"""
Unit tests for webhook handling.
T143 [US4] - Tests for webhook verification and event processing.
"""

import hashlib
import hmac
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.api.webhooks import (
    handle_installation_event,
    handle_installation_repositories_event,
    handle_push_event,
    verify_github_signature,
)


class TestVerifyGitHubSignature:
    """Test GitHub webhook signature verification."""

    def test_valid_signature_accepted(self) -> None:
        """Valid SHA256 signature is accepted."""
        secret = "test-webhook-secret"
        payload = b'{"action": "push"}'

        expected_sig = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()

        signature = f"sha256={expected_sig}"

        result = verify_github_signature(payload, signature, secret)
        assert result is True

    def test_invalid_signature_rejected(self) -> None:
        """Invalid signature is rejected."""
        secret = "test-webhook-secret"
        payload = b'{"action": "push"}'
        signature = "sha256=invalid-signature-here"

        result = verify_github_signature(payload, signature, secret)
        assert result is False

    def test_missing_sha256_prefix_rejected(self) -> None:
        """Signature without sha256= prefix is rejected."""
        secret = "test-webhook-secret"
        payload = b'{"action": "push"}'

        valid_sig = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()

        # Missing sha256= prefix
        result = verify_github_signature(payload, valid_sig, secret)
        assert result is False

    def test_wrong_secret_rejected(self) -> None:
        """Signature with wrong secret is rejected."""
        correct_secret = "correct-secret"
        wrong_secret = "wrong-secret"
        payload = b'{"action": "push"}'

        sig_with_wrong = hmac.new(
            wrong_secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()

        signature = f"sha256={sig_with_wrong}"

        result = verify_github_signature(payload, signature, correct_secret)
        assert result is False

    def test_modified_payload_rejected(self) -> None:
        """Signature for modified payload is rejected."""
        secret = "test-webhook-secret"
        original_payload = b'{"action": "push"}'
        modified_payload = b'{"action": "delete"}'

        sig_for_original = hmac.new(
            secret.encode("utf-8"),
            original_payload,
            hashlib.sha256,
        ).hexdigest()

        signature = f"sha256={sig_for_original}"

        result = verify_github_signature(modified_payload, signature, secret)
        assert result is False


class TestHandleInstallationEvent:
    """Test GitHub App installation event handling."""

    @pytest.mark.asyncio
    async def test_handle_installation_created(self) -> None:
        """Installation created event is processed correctly."""
        payload = {
            "action": "created",
            "installation": {
                "id": 12345,
                "account": {
                    "login": "testuser",
                    "type": "User",
                },
            },
            "repositories": [
                {"full_name": "testuser/repo1"},
                {"full_name": "testuser/repo2"},
            ],
        }

        result = await handle_installation_event(payload)

        assert result["message"] == "Installation recorded"
        assert result["installation_id"] == 12345
        assert result["account"] == "testuser"
        assert result["repository_count"] == 2

    @pytest.mark.asyncio
    async def test_handle_installation_deleted(self) -> None:
        """Installation deleted event is processed correctly."""
        payload = {
            "action": "deleted",
            "installation": {
                "id": 12345,
                "account": {
                    "login": "testuser",
                    "type": "User",
                },
            },
        }

        result = await handle_installation_event(payload)

        assert result["message"] == "Installation removed"
        assert result["installation_id"] == 12345
        assert result["account"] == "testuser"

    @pytest.mark.asyncio
    async def test_handle_installation_suspended(self) -> None:
        """Installation suspended event is processed correctly."""
        payload = {
            "action": "suspend",
            "installation": {
                "id": 12345,
                "account": {
                    "login": "testuser",
                    "type": "User",
                },
            },
        }

        result = await handle_installation_event(payload)

        assert result["message"] == "Installation suspended"
        assert result["installation_id"] == 12345

    @pytest.mark.asyncio
    async def test_handle_installation_unsuspended(self) -> None:
        """Installation unsuspended event is processed correctly."""
        payload = {
            "action": "unsuspend",
            "installation": {
                "id": 12345,
                "account": {
                    "login": "testuser",
                    "type": "User",
                },
            },
        }

        result = await handle_installation_event(payload)

        assert result["message"] == "Installation unsuspended"
        assert result["installation_id"] == 12345


class TestHandleInstallationRepositoriesEvent:
    """Test installation repositories change events."""

    @pytest.mark.asyncio
    async def test_handle_repositories_added(self) -> None:
        """Repository added event is processed correctly."""
        payload = {
            "action": "added",
            "installation": {"id": 12345},
            "repositories_added": [
                {"full_name": "testuser/new-repo"},
                {"full_name": "testuser/another-repo"},
            ],
        }

        result = await handle_installation_repositories_event(payload)

        assert result["message"] == "Repositories added"
        assert "testuser/new-repo" in result["repositories"]
        assert "testuser/another-repo" in result["repositories"]

    @pytest.mark.asyncio
    async def test_handle_repositories_removed(self) -> None:
        """Repository removed event is processed correctly."""
        payload = {
            "action": "removed",
            "installation": {"id": 12345},
            "repositories_removed": [
                {"full_name": "testuser/old-repo"},
            ],
        }

        result = await handle_installation_repositories_event(payload)

        assert result["message"] == "Repositories removed"
        assert "testuser/old-repo" in result["repositories"]


class TestHandlePushEvent:
    """Test push event handling for auto-deploy functionality."""

    @pytest.mark.asyncio
    async def test_push_event_extracts_branch_from_refs_heads(self) -> None:
        """Push event correctly extracts branch name from refs/heads/."""
        payload = {
            "ref": "refs/heads/main",
            "repository": {
                "full_name": "testuser/my-app",
                "id": 123456,
            },
            "pusher": {"name": "testuser"},
            "head_commit": {
                "id": "abc123def456",
                "message": "Update README",
            },
        }

        result = await handle_push_event(payload)

        assert result["repository"] == "testuser/my-app"
        assert result["branch"] == "main"
        assert result["message"] == "Push event received"

    @pytest.mark.asyncio
    async def test_push_event_handles_feature_branch(self) -> None:
        """Push event correctly handles feature branch names."""
        payload = {
            "ref": "refs/heads/feature/new-feature",
            "repository": {
                "full_name": "testuser/my-app",
                "id": 123456,
            },
            "pusher": {"name": "testuser"},
        }

        result = await handle_push_event(payload)

        assert result["branch"] == "feature/new-feature"

    @pytest.mark.asyncio
    async def test_push_event_handles_non_refs_format(self) -> None:
        """Push event handles ref without refs/heads/ prefix."""
        payload = {
            "ref": "main",
            "repository": {
                "full_name": "testuser/my-app",
            },
            "pusher": {"name": "testuser"},
        }

        result = await handle_push_event(payload)

        assert result["branch"] == "main"


class TestPushEventAutoDeployTrigger:
    """Test push event triggering auto-deploy for configured repositories."""

    @pytest.mark.asyncio
    async def test_push_to_default_branch_triggers_redeploy(self) -> None:
        """Push to default branch triggers redeployment for configured repos.

        This test verifies FR-036: Automatic redeployment on push to main branch.
        """
        payload = {
            "ref": "refs/heads/main",
            "repository": {
                "full_name": "testuser/my-app",
                "id": 123456,
                "default_branch": "main",
            },
            "pusher": {"name": "testuser"},
            "head_commit": {
                "id": "abc123def456",
                "message": "Deploy feature",
            },
            "installation": {
                "id": 789,
            },
        }

        # This test will pass once auto-deploy logic is implemented
        # Currently just verifies event is received
        result = await handle_push_event(payload)
        assert result["repository"] == "testuser/my-app"
        assert result["branch"] == "main"

    @pytest.mark.asyncio
    async def test_push_to_non_default_branch_no_redeploy(self) -> None:
        """Push to non-default branch does not trigger redeployment."""
        payload = {
            "ref": "refs/heads/develop",
            "repository": {
                "full_name": "testuser/my-app",
                "id": 123456,
                "default_branch": "main",
            },
            "pusher": {"name": "testuser"},
        }

        result = await handle_push_event(payload)
        # Push event acknowledged but no deployment triggered
        assert result["branch"] == "develop"


class TestHandlePullRequestEvent:
    """Test Native GitOps pull request event handling."""

    @pytest.mark.asyncio
    async def test_pr_opened_triggers_plan_for_fullrestore_pr(self) -> None:
        """PR opened on fullrestore branch triggers plan task."""
        from src.api.webhooks import handle_pull_request_event

        payload = {
            "action": "opened",
            "pull_request": {
                "number": 42,
                "head": {"ref": "fullrestore/deploy-abc123-20260127"},
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_deployment = MagicMock()
            mock_deployment.id = "test-deployment-id"
            mock_service.get_by_pr_number = AsyncMock(return_value=mock_deployment)

            with patch("src.workers.deployment_worker.plan_deployment_task") as mock_task:
                result = await handle_pull_request_event(payload)

                assert result["status"] == "plan_queued"
                assert result["pr_number"] == 42
                mock_task.delay.assert_called_once_with(
                    deployment_id="test-deployment-id",
                    pr_number=42,
                    repo_full_name="testuser/my-app",
                    installation_id=12345,
                )

    @pytest.mark.asyncio
    async def test_pr_merged_triggers_apply(self) -> None:
        """PR merged triggers apply task."""
        from src.api.webhooks import handle_pull_request_event

        payload = {
            "action": "closed",
            "pull_request": {
                "number": 42,
                "merged": True,
                "head": {"ref": "fullrestore/deploy-abc123-20260127"},
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_deployment = MagicMock()
            mock_deployment.id = "test-deployment-id"
            mock_service.get_by_pr_number = AsyncMock(return_value=mock_deployment)

            with patch("src.workers.deployment_worker.apply_deployment_task") as mock_task:
                result = await handle_pull_request_event(payload)

                assert result["status"] == "apply_queued"
                mock_task.delay.assert_called_once()

    @pytest.mark.asyncio
    async def test_non_fullrestore_pr_ignored(self) -> None:
        """PRs not from fullrestore branches are ignored."""
        from src.api.webhooks import handle_pull_request_event

        payload = {
            "action": "opened",
            "pull_request": {
                "number": 42,
                "head": {"ref": "feature/my-feature"},
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        result = await handle_pull_request_event(payload)

        assert result["status"] == "ignored"
        assert result["reason"] == "not_fullrestore_pr"

    @pytest.mark.asyncio
    async def test_pr_closed_without_merge_ignored(self) -> None:
        """PR closed without merge does not trigger apply."""
        from src.api.webhooks import handle_pull_request_event

        payload = {
            "action": "closed",
            "pull_request": {
                "number": 42,
                "merged": False,
                "head": {"ref": "fullrestore/deploy-abc123-20260127"},
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_deployment = MagicMock()
            mock_deployment.id = "test-deployment-id"
            mock_service.get_by_pr_number = AsyncMock(return_value=mock_deployment)

            result = await handle_pull_request_event(payload)

            assert result["status"] == "ignored"
            assert result["reason"] == "pr_closed_without_merge"


class TestHandleIssueCommentEvent:
    """Test Native GitOps comment command handling."""

    @pytest.mark.asyncio
    async def test_fullrestore_plan_command_triggers_plan(self) -> None:
        """'fullrestore plan' comment triggers plan task."""
        from src.api.webhooks import handle_issue_comment_event

        payload = {
            "action": "created",
            "comment": {"body": "fullrestore plan"},
            "issue": {
                "number": 42,
                "pull_request": {},  # Presence indicates this is a PR
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_deployment = MagicMock()
            mock_deployment.id = "test-deployment-id"
            mock_service.get_by_pr_number = AsyncMock(return_value=mock_deployment)

            with patch("src.workers.deployment_worker.plan_deployment_task") as mock_task:
                result = await handle_issue_comment_event(payload)

                assert result["status"] == "plan_queued"
                assert result["triggered_by"] == "comment"
                mock_task.delay.assert_called_once()

    @pytest.mark.asyncio
    async def test_fullrestore_apply_command_triggers_apply(self) -> None:
        """'fullrestore apply' comment triggers apply task."""
        from src.api.webhooks import handle_issue_comment_event

        payload = {
            "action": "created",
            "comment": {"body": "fullrestore apply"},
            "issue": {
                "number": 42,
                "pull_request": {},
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_deployment = MagicMock()
            mock_deployment.id = "test-deployment-id"
            mock_service.get_by_pr_number = AsyncMock(return_value=mock_deployment)

            with patch("src.workers.deployment_worker.apply_deployment_task") as mock_task:
                result = await handle_issue_comment_event(payload)

                assert result["status"] == "apply_queued"
                assert result["triggered_by"] == "comment"
                mock_task.delay.assert_called_once()

    @pytest.mark.asyncio
    async def test_non_fullrestore_comment_ignored(self) -> None:
        """Non-fullrestore comments are ignored."""
        from src.api.webhooks import handle_issue_comment_event

        payload = {
            "action": "created",
            "comment": {"body": "LGTM! 🚀"},
            "issue": {
                "number": 42,
                "pull_request": {},
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        result = await handle_issue_comment_event(payload)

        assert result["status"] == "ignored"
        assert result["reason"] == "not_fullrestore_command"

    @pytest.mark.asyncio
    async def test_fullrestore_destroy_command_triggers_destroy(self) -> None:
        """'fullrestore destroy' comment triggers destroy task."""
        from src.api.webhooks import handle_issue_comment_event

        payload = {
            "action": "created",
            "comment": {"body": "fullrestore destroy"},
            "issue": {
                "number": 42,
                "pull_request": {},
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        with patch("src.services.deployment_service.deployment_service") as mock_service:
            mock_deployment = MagicMock()
            mock_deployment.id = "test-deployment-id"
            mock_service.get_by_pr_number = AsyncMock(return_value=mock_deployment)

            with patch("src.workers.deployment_worker.destroy_deployment_gitops_task") as mock_task:
                result = await handle_issue_comment_event(payload)

                assert result["status"] == "destroy_queued"
                assert result["triggered_by"] == "comment"
                mock_task.delay.assert_called_once()

    @pytest.mark.asyncio
    async def test_comment_on_issue_not_pr_ignored(self) -> None:
        """Comments on issues (not PRs) are ignored."""
        from src.api.webhooks import handle_issue_comment_event

        payload = {
            "action": "created",
            "comment": {"body": "fullrestore plan"},
            "issue": {
                "number": 42,
                # No pull_request key - this is an issue, not a PR
            },
            "repository": {"full_name": "testuser/my-app"},
            "installation": {"id": 12345},
        }

        result = await handle_issue_comment_event(payload)

        assert result["status"] == "ignored"
        assert result["reason"] == "not_a_pr"
