"""Unit tests for deployment PR service GitHub installation handling."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.services.deployment_pr_service import DeploymentPRError, DeploymentPRService


@pytest.mark.asyncio
async def test_get_access_token_for_repo_uses_repository_installation_lookup() -> None:
    """Should resolve access token from repository installation, not user installation."""
    service = DeploymentPRService()

    with (
        patch(
            "src.services.deployment_pr_service.github_service.get_installation_for_repo",
            new_callable=AsyncMock,
            return_value={"id": 42, "permissions": {"pull_requests": "write"}},
        ) as mock_get_installation,
        patch(
            "src.services.deployment_pr_service.github_service.get_installation_access_token",
            new_callable=AsyncMock,
            return_value="installation-token",
        ) as mock_get_token,
    ):
        token = await service._get_access_token_for_repo("owner/repo", "some-user")

    assert token == "installation-token"
    mock_get_installation.assert_awaited_once_with("owner/repo")
    mock_get_token.assert_awaited_once_with(42)


@pytest.mark.asyncio
async def test_get_access_token_for_repo_requires_pr_write_permission() -> None:
    """Should fail fast when GitHub App installation lacks pull request write permission."""
    service = DeploymentPRService()

    with (
        patch(
            "src.services.deployment_pr_service.github_service.get_installation_for_repo",
            new_callable=AsyncMock,
            return_value={"id": 42, "permissions": {"pull_requests": "read"}},
        ),
        pytest.raises(DeploymentPRError) as exc_info,
    ):
        await service._get_access_token_for_repo("owner/repo", "some-user")

    assert exc_info.value.code == "forbidden"
    assert "pull_requests:write" in exc_info.value.message


@pytest.mark.asyncio
async def test_approve_and_merge_pr_queues_apply_task() -> None:
    """Approving a deployment PR should merge and enqueue apply task directly."""
    service = DeploymentPRService()
    user_uuid = uuid4()
    deployment_uuid = uuid4()
    repository_uuid = uuid4()

    deployment = MagicMock()
    deployment.user_id = user_uuid
    deployment.repository_id = repository_uuid
    deployment.provider = "digitalocean"

    with (
        patch(
            "src.services.deployment_pr_service.deployment_service.get_deployment",
            new_callable=AsyncMock,
            return_value=deployment,
        ),
        patch(
            "src.services.deployment_pr_service.deployment_repository.get_by_id",
            new_callable=AsyncMock,
            return_value={"use_gitops": True, "pull_request_number": 7},
        ),
        patch.object(service, "_get_repo_full_name", new_callable=AsyncMock, return_value="owner/repo"),
        patch.object(
            service,
            "_get_repo_installation",
            new_callable=AsyncMock,
            return_value={"id": 42, "permissions": {"pull_requests": "write"}},
        ),
        patch(
            "src.services.deployment_pr_service.github_service.get_installation_access_token",
            new_callable=AsyncMock,
            return_value="installation-token",
        ),
        patch(
            "src.services.deployment_pr_service.gitops_service.get_pr_details",
            new_callable=AsyncMock,
            return_value={"pr": {"mergeable": True}},
        ),
        patch(
            "src.services.deployment_pr_service.gitops_service.approve_and_merge",
            new_callable=AsyncMock,
            return_value={"sha": "merge-sha"},
        ),
        patch(
            "src.services.deployment_pr_service.deployment_service.update_gitops_fields",
            new_callable=AsyncMock,
        ),
        patch(
            "src.services.deployment_pr_service.deployment_service.update_deployment_status",
            new_callable=AsyncMock,
        ) as mock_update_status,
        patch("src.workers.deployment_worker.apply_deployment_task.delay") as mock_apply_delay,
    ):
        result = await service.approve_and_merge_pr(
            deployment_id=str(deployment_uuid),
            user_uuid=user_uuid,
            github_username="octocat",
            actor_user_id="actor-123",
        )

    assert result["success"] is True
    assert result["merge_sha"] == "merge-sha"
    assert result["apply_queued"] is True
    assert "Apply has been queued" in result["message"]
    mock_apply_delay.assert_called_once_with(
        deployment_id=str(deployment_uuid),
        pr_number=7,
        repo_full_name="owner/repo",
        installation_id=42,
        user_id=str(user_uuid),
        provider="digitalocean",
    )
    mock_update_status.assert_awaited_once()


@pytest.mark.asyncio
async def test_approve_and_merge_pr_falls_back_to_webhook_when_enqueue_fails() -> None:
    """If direct apply enqueue fails, response should succeed with webhook fallback message."""
    service = DeploymentPRService()
    user_uuid = uuid4()
    deployment_uuid = uuid4()
    repository_uuid = uuid4()

    deployment = MagicMock()
    deployment.user_id = user_uuid
    deployment.repository_id = repository_uuid
    deployment.provider = "digitalocean"

    with (
        patch(
            "src.services.deployment_pr_service.deployment_service.get_deployment",
            new_callable=AsyncMock,
            return_value=deployment,
        ),
        patch(
            "src.services.deployment_pr_service.deployment_repository.get_by_id",
            new_callable=AsyncMock,
            return_value={"use_gitops": True, "pull_request_number": 7},
        ),
        patch.object(service, "_get_repo_full_name", new_callable=AsyncMock, return_value="owner/repo"),
        patch.object(
            service,
            "_get_repo_installation",
            new_callable=AsyncMock,
            return_value={"id": 42, "permissions": {"pull_requests": "write"}},
        ),
        patch(
            "src.services.deployment_pr_service.github_service.get_installation_access_token",
            new_callable=AsyncMock,
            return_value="installation-token",
        ),
        patch(
            "src.services.deployment_pr_service.gitops_service.get_pr_details",
            new_callable=AsyncMock,
            return_value={"pr": {"mergeable": True}},
        ),
        patch(
            "src.services.deployment_pr_service.gitops_service.approve_and_merge",
            new_callable=AsyncMock,
            return_value={"sha": "merge-sha"},
        ),
        patch(
            "src.services.deployment_pr_service.deployment_service.update_gitops_fields",
            new_callable=AsyncMock,
        ),
        patch(
            "src.services.deployment_pr_service.deployment_service.update_deployment_status",
            new_callable=AsyncMock,
        ) as mock_update_status,
        patch(
            "src.workers.deployment_worker.apply_deployment_task.delay",
            side_effect=RuntimeError("celery unavailable"),
        ),
    ):
        result = await service.approve_and_merge_pr(
            deployment_id=str(deployment_uuid),
            user_uuid=user_uuid,
            github_username="octocat",
            actor_user_id="actor-123",
        )

    assert result["success"] is True
    assert result["apply_queued"] is False
    assert "Waiting for GitHub webhook" in result["message"]
    mock_update_status.assert_not_awaited()
