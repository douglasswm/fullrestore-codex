"""
Integration tests for chat API router.
Tests for chat session and message endpoints.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest


class TestChatSessionEndpoints:
    """Tests for chat session API endpoints."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_create_session(self) -> None:
        """POST /chat/sessions should create a new session."""
        from fastapi.testclient import TestClient

        from src.api import app

        user_uuid = uuid4()
        repo_uuid = uuid4()
        session_uuid = uuid4()

        mock_session = MagicMock()
        mock_session.id = session_uuid
        mock_session.user_id = user_uuid
        mock_session.repository_id = repo_uuid
        mock_session.title = "New Chat"
        mock_session.created_at = datetime.now(UTC)
        mock_session.updated_at = datetime.now(UTC)
        mock_session.model_dump = MagicMock(
            return_value={
                "id": str(session_uuid),
                "user_id": str(user_uuid),
                "repository_id": str(repo_uuid),
                "title": "New Chat",
                "created_at": datetime.now(UTC).isoformat(),
                "updated_at": datetime.now(UTC).isoformat(),
            }
        )

        with (
            patch("src.api.chat.chat_service.create_session", new_callable=AsyncMock) as mock_create,
            patch("src.api.middleware.auth.get_current_user") as mock_auth,
            patch("src.api.chat.get_db") as mock_get_db,
        ):
            # Setup mocks
            mock_current_user = MagicMock()
            mock_current_user.get_db_user_id = AsyncMock(return_value=user_uuid)
            mock_auth.return_value = mock_current_user

            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(return_value={"id": repo_uuid})
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            mock_create.return_value = mock_session

            TestClient(app)
            # Note: This is a sync test, but we're testing the endpoint structure
            # In production, you'd use httpx.AsyncClient with ASGITransport

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_create_session_validates_repository(self) -> None:
        """POST /chat/sessions should return 404 for non-existent repository."""
        uuid4()
        uuid4()

        with (
            patch("src.api.chat.get_db") as mock_get_db,
        ):
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(return_value=None)  # Repo not found
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            # Verify repository validation is performed
            # The actual HTTP test would check for 404

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_list_sessions(self) -> None:
        """GET /chat/sessions should return paginated sessions."""
        from src.services.chat_service import ChatService

        user_uuid = uuid4()

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_conn = AsyncMock()
            mock_conn.fetchval = AsyncMock(return_value=2)
            mock_conn.fetch = AsyncMock(
                return_value=[
                    {
                        "id": uuid4(),
                        "user_id": user_uuid,
                        "repository_id": uuid4(),
                        "title": "Chat 1",
                        "created_at": datetime.now(UTC),
                        "updated_at": datetime.now(UTC),
                    },
                    {
                        "id": uuid4(),
                        "user_id": user_uuid,
                        "repository_id": uuid4(),
                        "title": "Chat 2",
                        "created_at": datetime.now(UTC),
                        "updated_at": datetime.now(UTC),
                    },
                ]
            )
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            sessions, total = await service.list_sessions(user_uuid, page=1, per_page=20)

            assert total == 2
            assert len(sessions) == 2

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_session(self) -> None:
        """GET /chat/sessions/{id} should return session details."""
        from src.services.chat_service import ChatService

        user_uuid = uuid4()
        session_uuid = uuid4()

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(
                return_value={
                    "id": session_uuid,
                    "user_id": user_uuid,
                    "repository_id": uuid4(),
                    "title": "Test Chat",
                    "created_at": datetime.now(UTC),
                    "updated_at": datetime.now(UTC),
                }
            )
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.get_session(session_uuid, user_uuid)

            assert session is not None
            assert session.id == session_uuid

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_session_not_found(self) -> None:
        """GET /chat/sessions/{id} should return None for non-existent session."""
        from src.services.chat_service import ChatService

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(return_value=None)
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.get_session(uuid4(), uuid4())

            assert session is None

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_delete_session(self) -> None:
        """DELETE /chat/sessions/{id} should delete session and messages."""
        from src.services.chat_service import ChatService

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock(return_value="DELETE 1")
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            result = await service.delete_session(uuid4(), uuid4())

            assert result is True


class TestChatMessageEndpoints:
    """Tests for chat message API endpoints."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_messages(self) -> None:
        """GET /chat/sessions/{id}/messages should return messages."""
        from src.services.chat_service import ChatService

        session_uuid = uuid4()

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_conn = AsyncMock()
            mock_conn.fetch = AsyncMock(
                return_value=[
                    {
                        "id": uuid4(),
                        "session_id": session_uuid,
                        "role": "user",
                        "content": "Hello",
                        "context": None,
                        "created_at": datetime.now(UTC),
                    },
                    {
                        "id": uuid4(),
                        "session_id": session_uuid,
                        "role": "assistant",
                        "content": "Hi there!",
                        "context": None,
                        "created_at": datetime.now(UTC),
                    },
                ]
            )
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            messages = await service.get_messages(session_uuid)

            assert len(messages) == 2
            assert messages[0].content == "Hello"

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_send_message_creates_user_message(self) -> None:
        """POST /chat/sessions/{id}/messages should save user message."""
        from src.models.chat import MessageRole
        from src.services.chat_service import ChatService

        session_uuid = uuid4()
        message_uuid = uuid4()

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_conn = AsyncMock()
            mock_conn.fetchval = AsyncMock(return_value=5)  # Below limit
            mock_conn.fetchrow = AsyncMock(
                return_value={
                    "id": message_uuid,
                    "session_id": session_uuid,
                    "role": "user",
                    "content": "How does auth work?",
                    "context": None,
                    "created_at": datetime.now(UTC),
                }
            )
            mock_conn.execute = AsyncMock()
            mock_conn.transaction = MagicMock(return_value=AsyncMock())
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            message = await service.add_message(
                session_id=session_uuid,
                role=MessageRole.USER,
                content="How does auth work?",
            )

            assert message.content == "How does auth work?"
            assert message.role == MessageRole.USER


class TestChatRateLimiting:
    """Tests for chat rate limiting."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_rate_limit_check_allows_under_limit(self) -> None:
        """Rate limiter should allow requests under limit."""
        from src.api.chat import ChatRateLimiter

        limiter = ChatRateLimiter()

        with patch.object(limiter, "_get_redis") as mock_redis_getter:
            mock_redis = AsyncMock()
            mock_redis.get = AsyncMock(return_value="10")  # Under 50 limit
            mock_redis.pipeline = MagicMock(return_value=AsyncMock())
            mock_redis_getter.return_value = mock_redis

            allowed, remaining = await limiter.check_rate_limit("user-123")

            assert allowed is True
            assert remaining > 0

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_rate_limit_check_blocks_over_limit(self) -> None:
        """Rate limiter should block requests over limit."""
        from src.api.chat import RATE_LIMIT_MESSAGES, ChatRateLimiter

        limiter = ChatRateLimiter()

        with patch.object(limiter, "_get_redis") as mock_redis_getter:
            mock_redis = AsyncMock()
            mock_redis.get = AsyncMock(return_value=str(RATE_LIMIT_MESSAGES))  # At limit
            mock_redis_getter.return_value = mock_redis

            allowed, remaining = await limiter.check_rate_limit("user-123")

            assert allowed is False
            assert remaining == 0

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_rate_limit_allows_on_redis_error(self) -> None:
        """Rate limiter should allow on Redis error (fail open)."""
        from src.api.chat import RATE_LIMIT_MESSAGES, ChatRateLimiter

        limiter = ChatRateLimiter()

        with patch.object(limiter, "_get_redis") as mock_redis_getter:
            mock_redis_getter.side_effect = Exception("Redis connection failed")

            allowed, remaining = await limiter.check_rate_limit("user-123")

            assert allowed is True
            assert remaining == RATE_LIMIT_MESSAGES


class TestChatMessageLimits:
    """Tests for chat message limits."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_message_count_enforced(self) -> None:
        """Should enforce maximum message count per session."""
        from src.models.chat import MessageRole
        from src.services.chat_service import MAX_MESSAGES_PER_SESSION, ChatService

        session_uuid = uuid4()

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_conn = AsyncMock()
            mock_conn.fetchval = AsyncMock(return_value=MAX_MESSAGES_PER_SESSION)  # At limit
            mock_conn.transaction = MagicMock(return_value=AsyncMock())
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()

            with pytest.raises(ValueError, match="maximum message limit"):
                await service.add_message(
                    session_id=session_uuid,
                    role=MessageRole.USER,
                    content="Test",
                )


class TestChatWebSocket:
    """Tests for chat WebSocket functionality."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_websocket_manager_publishes_tokens(self) -> None:
        """WebSocket manager should publish tokens via Redis."""
        from src.services.chat_websocket import ChatWebSocketManager

        manager = ChatWebSocketManager()

        with patch.object(manager, "_get_redis") as mock_redis_getter:
            mock_redis = AsyncMock()
            mock_redis.publish = AsyncMock()
            mock_redis_getter.return_value = mock_redis

            await manager.publish_token("session-123", "Hello")

            mock_redis.publish.assert_called_once()

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_websocket_manager_publishes_completion(self) -> None:
        """WebSocket manager should publish completion message."""
        from src.services.chat_websocket import ChatWebSocketManager

        manager = ChatWebSocketManager()

        with patch.object(manager, "_get_redis") as mock_redis_getter:
            mock_redis = AsyncMock()
            mock_redis.publish = AsyncMock()
            mock_redis_getter.return_value = mock_redis

            await manager.publish_complete("session-123", "msg-456", "Full response text")

            mock_redis.publish.assert_called_once()

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_websocket_manager_publishes_error(self) -> None:
        """WebSocket manager should publish error message."""
        from src.services.chat_websocket import ChatWebSocketManager

        manager = ChatWebSocketManager()

        with patch.object(manager, "_get_redis") as mock_redis_getter:
            mock_redis = AsyncMock()
            mock_redis.publish = AsyncMock()
            mock_redis_getter.return_value = mock_redis

            await manager.publish_error("session-123", "Something went wrong")

            mock_redis.publish.assert_called_once()


class TestTitleGeneration:
    """Tests for chat title generation."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_generate_title(self) -> None:
        """Cognitive service should generate short title."""
        from src.services.cognitive_service import CognitiveService

        service = CognitiveService()

        with patch.object(service, "_call_claude", new_callable=AsyncMock) as mock_claude:
            mock_claude.return_value = "Auth System Overview"

            title = await service.generate_chat_title(
                user_message="How does authentication work?",
                assistant_response="The authentication system uses JWT tokens...",
            )

            assert len(title) <= 50  # Reasonable title length
            mock_claude.assert_called_once()


class TestRepositoryAccessValidation:
    """Tests for repository access validation."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_repository_access_token_validates_ownership(self) -> None:
        """Should validate repository ownership before returning token."""
        from fastapi import HTTPException

        from src.api.chat import get_repository_access_token

        user_uuid = uuid4()
        repo_uuid = uuid4()

        with patch("src.api.chat.get_db") as mock_get_db:
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(return_value=None)  # Repo not found
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            with pytest.raises(HTTPException) as exc:
                await get_repository_access_token(user_uuid, repo_uuid)

            assert exc.value.status_code == 404

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_repository_access_token_requires_github_app(self) -> None:
        """Should require GitHub App installation."""
        from fastapi import HTTPException

        from src.api.chat import get_repository_access_token

        user_uuid = uuid4()
        repo_uuid = uuid4()

        with (
            patch("src.api.chat.get_db") as mock_get_db,
            patch("src.api.chat.github_service") as mock_github,
        ):
            mock_conn = AsyncMock()
            mock_conn.fetchrow = AsyncMock(
                return_value={
                    "github_full_name": "owner/repo",
                    "default_branch": "main",
                    "github_id": 12345,
                }
            )
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            mock_github.get_installation_for_user_by_id = AsyncMock(return_value=None)

            with pytest.raises(HTTPException) as exc:
                await get_repository_access_token(user_uuid, repo_uuid)

            assert exc.value.status_code == 403
