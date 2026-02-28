"""Unit tests for shared chat deployment orchestration service."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.services.chat_deployment_orchestration_service import ChatDeploymentOrchestrationError


@pytest.mark.asyncio
async def test_reuses_existing_active_deployment_when_already_approved() -> None:
    """Repeated approvals should return existing deployment details instead of conflict."""
    from src.models.deployment import DeploymentStatus
    from src.services.chat_deployment_orchestration_service import ChatDeploymentOrchestrationService

    service = ChatDeploymentOrchestrationService()
    session_id = uuid4()
    user_id = uuid4()
    deployment_id = uuid4()

    session = MagicMock()
    session.id = session_id
    session.chat_flow_phase = "terraform_generated"
    session.plan_approved = True
    session.plan_approved_at = None
    session.active_deployment_id = deployment_id

    deployment = MagicMock()
    deployment.id = deployment_id
    deployment.user_id = user_id
    deployment.status = DeploymentStatus.PENDING_REVIEW

    with (
        patch("src.services.chat_deployment_orchestration_service.chat_service.get_session", new_callable=AsyncMock, return_value=session),
        patch(
            "src.services.chat_deployment_orchestration_service.deployment_service.get_deployment",
            new_callable=AsyncMock,
            return_value=deployment,
        ) as mock_get_deployment,
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.mark_plan_approved_if_unset",
            new_callable=AsyncMock,
        ) as mock_mark_approved,
    ):
        result = await service.create_deployment_pr_from_session(
            session_id=session_id,
            user_uuid=user_id,
            request_credentials=None,
        )

    assert result.session_id == session_id
    assert result.deployment_id == deployment_id
    assert result.status == "pending_review"
    assert "awaiting review" in result.message
    assert mock_get_deployment.await_count >= 1
    mock_get_deployment.assert_any_await(deployment_id)
    mock_mark_approved.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_pr_sets_active_deployment_before_queue() -> None:
    """New approvals should persist active deployment ID before queueing worker task."""
    from src.services.chat_deployment_orchestration_service import ChatDeploymentOrchestrationService

    service = ChatDeploymentOrchestrationService()
    session_id = uuid4()
    user_id = uuid4()
    repository_id = uuid4()
    deployment_id = uuid4()

    session = MagicMock()
    session.id = session_id
    session.repository_id = repository_id
    session.chat_flow_phase = "terraform_generated"
    session.plan_approved = False
    session.current_intent = {"provider": "digitalocean"}
    session.terraform_result = {"resource_count": 1}
    session.terraform_files = {"main.tf": 'resource "x" "y" {}'}
    session.target_repository = None
    session.active_deployment_id = None

    approved_session = MagicMock()
    approved_session.id = session_id

    deployment_record = MagicMock()
    deployment_record.id = deployment_id

    with (
        patch("src.services.chat_deployment_orchestration_service.chat_service.get_session", new_callable=AsyncMock, return_value=session),
        patch.object(service, "_resolve_provider_credentials", new_callable=AsyncMock, return_value={"do_token": "token"}),
        patch.object(service, "_get_repository_access_token", new_callable=AsyncMock, return_value=("gh", "owner/repo", "main")),
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.mark_plan_approved_if_unset",
            new_callable=AsyncMock,
            return_value=approved_session,
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.deployment_service.create_deployment",
            new_callable=AsyncMock,
            return_value=deployment_record,
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.set_active_deployment",
            new_callable=AsyncMock,
        ) as mock_set_active_deployment,
        patch(
            "src.workers.chat_deployment_task.deploy_from_chat_task.delay",
            return_value=MagicMock(id="task-1"),
        ),
    ):
        result = await service.create_deployment_pr_from_session(
            session_id=session_id,
            user_uuid=user_id,
            request_credentials=None,
        )

    assert result.deployment_id == deployment_id
    assert result.status == "generating"
    mock_set_active_deployment.assert_awaited_once_with(
        session_id=session_id,
        deployment_id=deployment_id,
        user_id=user_id,
    )


@pytest.mark.asyncio
async def test_stale_plan_approval_without_active_deployment_is_cleared() -> None:
    """Stale lock with no active deployment should be auto-cleared and retried."""
    from src.services.chat_deployment_orchestration_service import ChatDeploymentOrchestrationService

    service = ChatDeploymentOrchestrationService()
    session_id = uuid4()
    user_id = uuid4()
    repository_id = uuid4()
    deployment_id = uuid4()

    stale_session = MagicMock()
    stale_session.id = session_id
    stale_session.repository_id = repository_id
    stale_session.chat_flow_phase = "terraform_generated"
    stale_session.plan_approved = True
    stale_session.plan_approved_at = datetime.now(UTC) - timedelta(minutes=10)
    stale_session.active_deployment_id = None
    stale_session.current_intent = {"provider": "digitalocean"}
    stale_session.terraform_result = {"resource_count": 1}
    stale_session.terraform_files = {"main.tf": 'resource "x" "y" {}'}
    stale_session.target_repository = None

    cleared_session = MagicMock()
    cleared_session.id = session_id
    cleared_session.repository_id = repository_id
    cleared_session.chat_flow_phase = "terraform_generated"
    cleared_session.plan_approved = False
    cleared_session.active_deployment_id = None
    cleared_session.current_intent = stale_session.current_intent
    cleared_session.terraform_result = stale_session.terraform_result
    cleared_session.terraform_files = stale_session.terraform_files
    cleared_session.target_repository = None

    deployment_record = MagicMock()
    deployment_record.id = deployment_id

    with (
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.get_session",
            new_callable=AsyncMock,
            return_value=stale_session,
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.clear_plan_approval",
            new_callable=AsyncMock,
            return_value=cleared_session,
        ) as mock_clear_plan_approval,
        patch.object(service, "_resolve_provider_credentials", new_callable=AsyncMock, return_value={"do_token": "token"}),
        patch.object(service, "_get_repository_access_token", new_callable=AsyncMock, return_value=("gh", "owner/repo", "main")),
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.mark_plan_approved_if_unset",
            new_callable=AsyncMock,
            return_value=cleared_session,
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.deployment_service.create_deployment",
            new_callable=AsyncMock,
            return_value=deployment_record,
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.set_active_deployment",
            new_callable=AsyncMock,
        ),
        patch(
            "src.workers.chat_deployment_task.deploy_from_chat_task.delay",
            return_value=MagicMock(id="task-2"),
        ),
    ):
        result = await service.create_deployment_pr_from_session(
            session_id=session_id,
            user_uuid=user_id,
            request_credentials=None,
        )

    assert result.deployment_id == deployment_id
    assert result.status == "generating"
    mock_clear_plan_approval.assert_awaited_once_with(session_id, user_id)


@pytest.mark.asyncio
async def test_failed_active_deployment_lock_is_cleared_before_retry() -> None:
    """Failed active deployments should unlock session and allow a fresh PR creation."""
    from src.models.deployment import DeploymentStatus
    from src.services.chat_deployment_orchestration_service import ChatDeploymentOrchestrationService

    service = ChatDeploymentOrchestrationService()
    session_id = uuid4()
    user_id = uuid4()
    repository_id = uuid4()
    old_deployment_id = uuid4()
    new_deployment_id = uuid4()

    locked_session = MagicMock()
    locked_session.id = session_id
    locked_session.repository_id = repository_id
    locked_session.chat_flow_phase = "terraform_generated"
    locked_session.plan_approved = True
    locked_session.plan_approved_at = datetime.now(UTC)
    locked_session.active_deployment_id = old_deployment_id
    locked_session.current_intent = {"provider": "digitalocean"}
    locked_session.terraform_result = {"resource_count": 1}
    locked_session.terraform_files = {"main.tf": 'resource "x" "y" {}'}
    locked_session.target_repository = None

    unlocked_session = MagicMock()
    unlocked_session.id = session_id
    unlocked_session.repository_id = repository_id
    unlocked_session.chat_flow_phase = "terraform_generated"
    unlocked_session.plan_approved = False
    unlocked_session.plan_approved_at = None
    unlocked_session.active_deployment_id = None
    unlocked_session.current_intent = locked_session.current_intent
    unlocked_session.terraform_result = locked_session.terraform_result
    unlocked_session.terraform_files = locked_session.terraform_files
    unlocked_session.target_repository = None

    failed_deployment = MagicMock()
    failed_deployment.id = old_deployment_id
    failed_deployment.user_id = user_id
    failed_deployment.status = DeploymentStatus.FAILED

    new_deployment = MagicMock()
    new_deployment.id = new_deployment_id

    with (
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.get_session",
            new_callable=AsyncMock,
            return_value=locked_session,
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.deployment_service.get_deployment",
            new_callable=AsyncMock,
            return_value=failed_deployment,
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.clear_plan_approval",
            new_callable=AsyncMock,
            return_value=unlocked_session,
        ) as mock_clear_plan_approval,
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.set_active_deployment",
            new_callable=AsyncMock,
            side_effect=[unlocked_session, unlocked_session],
        ) as mock_set_active_deployment,
        patch.object(service, "_resolve_provider_credentials", new_callable=AsyncMock, return_value={"do_token": "token"}),
        patch.object(service, "_get_repository_access_token", new_callable=AsyncMock, return_value=("gh", "owner/repo", "main")),
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.mark_plan_approved_if_unset",
            new_callable=AsyncMock,
            return_value=unlocked_session,
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.deployment_service.create_deployment",
            new_callable=AsyncMock,
            return_value=new_deployment,
        ),
        patch(
            "src.workers.chat_deployment_task.deploy_from_chat_task.delay",
            return_value=MagicMock(id="task-3"),
        ),
    ):
        result = await service.create_deployment_pr_from_session(
            session_id=session_id,
            user_uuid=user_id,
            request_credentials=None,
        )

    assert result.deployment_id == new_deployment_id
    assert result.status == "generating"
    mock_clear_plan_approval.assert_awaited_once_with(session_id, user_id)
    assert mock_set_active_deployment.await_count >= 2


@pytest.mark.asyncio
async def test_preflight_repo_access_failure_does_not_lock_plan_approval() -> None:
    """Repository access failures should return immediately without setting plan lock."""
    from src.services.chat_deployment_orchestration_service import ChatDeploymentOrchestrationService

    service = ChatDeploymentOrchestrationService()
    session_id = uuid4()
    user_id = uuid4()
    repository_id = uuid4()

    session = MagicMock()
    session.id = session_id
    session.repository_id = repository_id
    session.chat_flow_phase = "terraform_generated"
    session.plan_approved = False
    session.current_intent = {"provider": "digitalocean"}
    session.terraform_result = {"resource_count": 1}
    session.terraform_files = {"main.tf": 'resource "x" "y" {}'}
    session.target_repository = "owner/repo"
    session.active_deployment_id = None

    with (
        patch("src.services.chat_deployment_orchestration_service.chat_service.get_session", new_callable=AsyncMock, return_value=session),
        patch.object(service, "_resolve_provider_credentials", new_callable=AsyncMock, return_value={"do_token": "token"}),
        patch.object(
            service,
            "_get_repository_access_token",
            new_callable=AsyncMock,
            side_effect=ChatDeploymentOrchestrationError(
                "forbidden",
                "GitHub App is not installed for repository owner/repo.",
            ),
        ),
        patch(
            "src.services.chat_deployment_orchestration_service.chat_service.mark_plan_approved_if_unset",
            new_callable=AsyncMock,
        ) as mock_mark_plan_approved,
        pytest.raises(ChatDeploymentOrchestrationError) as exc_info,
    ):
        await service.create_deployment_pr_from_session(
            session_id=session_id,
            user_uuid=user_id,
            request_credentials=None,
        )

    assert exc_info.value.code == "forbidden"
    mock_mark_plan_approved.assert_not_awaited()
