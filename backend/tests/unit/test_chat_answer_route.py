"""Tests for chat answer routing in approval-decision flows."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException


@pytest.mark.asyncio
async def test_terraform_approval_decision_creates_pr() -> None:
    """`terraform_approval=approve` should queue deployment PR creation."""
    from src.api.chat import AnswerQuestionRequest, answer_question
    from src.services.chat_deployment_orchestration_service import DeploymentCreatePRResult

    session_id = uuid4()
    user_uuid = uuid4()
    deployment_id = uuid4()

    current_user = MagicMock()
    current_user.get_db_user_id = AsyncMock(return_value=user_uuid)

    session = MagicMock()
    result = DeploymentCreatePRResult(
        session_id=session_id,
        deployment_id=deployment_id,
        status="generating",
        message="Deployment started. A pull request will be created for review.",
    )
    request = AnswerQuestionRequest(
        question_id="decision-1",
        answer="approve",
        decision_type="terraform_approval",
    )

    with (
        patch("src.api.chat.chat_service.get_session", new_callable=AsyncMock, return_value=session),
        patch("src.api.chat.chat_service.add_message", new_callable=AsyncMock) as mock_add_message,
        patch(
            "src.api.chat.chat_deployment_orchestration_service.create_deployment_pr_from_session",
            new_callable=AsyncMock,
            return_value=result,
        ) as mock_create_pr,
    ):
        response = await answer_question(session_id, request, current_user)

    assert response.session_id == str(session_id)
    assert response.status == "generating"
    assert response.message == result.message
    mock_add_message.assert_awaited_once()
    mock_create_pr.assert_awaited_once_with(
        session_id=session_id,
        user_uuid=user_uuid,
        request_credentials=None,
    )


@pytest.mark.asyncio
async def test_terraform_approval_decision_maps_conflict_error() -> None:
    """Conflicts from shared orchestration should map to HTTP 409."""
    from src.api.chat import AnswerQuestionRequest, answer_question
    from src.services.chat_deployment_orchestration_service import ChatDeploymentOrchestrationError

    session_id = uuid4()
    user_uuid = uuid4()

    current_user = MagicMock()
    current_user.get_db_user_id = AsyncMock(return_value=user_uuid)
    request = AnswerQuestionRequest(
        question_id="decision-2",
        answer="approve",
        decision_type="terraform_approval",
    )

    with (
        patch("src.api.chat.chat_service.get_session", new_callable=AsyncMock, return_value=MagicMock()),
        patch("src.api.chat.chat_service.add_message", new_callable=AsyncMock),
        patch(
            "src.api.chat.chat_deployment_orchestration_service.create_deployment_pr_from_session",
            new_callable=AsyncMock,
            side_effect=ChatDeploymentOrchestrationError(
                code="conflict",
                message="This plan has already been approved and is being deployed.",
            ),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await answer_question(session_id, request, current_user)

    assert exc_info.value.status_code == 409
    assert "already been approved" in str(exc_info.value.detail)
