"""
Unit tests for chat_service.
Tests for chat session and message persistence.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.models.chat import (
    ChatMessage,
    ChatSession,
    FileContext,
    MessageRole,
)
from src.services.chat_service import (
    MAX_MESSAGES_PER_SESSION,
    MESSAGE_HISTORY_LIMIT,
    ChatService,
)


class TestChatServiceConstants:
    """Test chat service constants."""

    def test_max_messages_per_session(self) -> None:
        """Max messages per session should be 200."""
        assert MAX_MESSAGES_PER_SESSION == 200

    def test_message_history_limit(self) -> None:
        """Message history limit for Claude should be 10."""
        assert MESSAGE_HISTORY_LIMIT == 10


class TestChatSessionCRUD:
    """Tests for chat session CRUD operations."""

    @pytest.fixture
    def mock_conn(self):
        """Create mock database connection."""
        conn = AsyncMock()
        return conn

    @pytest.fixture
    def sample_session_row(self):
        """Create sample session data."""
        return {
            "id": uuid4(),
            "user_id": uuid4(),
            "repository_id": uuid4(),
            "title": "Test Chat",
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }

    @pytest.mark.asyncio
    async def test_create_session(self, mock_conn, sample_session_row) -> None:
        """Should create a new chat session."""
        mock_conn.fetchrow = AsyncMock(return_value=sample_session_row)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.create_session(
                user_id=sample_session_row["user_id"],
                repository_id=sample_session_row["repository_id"],
                title="Test Chat",
            )

            assert session.title == "Test Chat"
            assert session.user_id == sample_session_row["user_id"]
            mock_conn.fetchrow.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_session_default_title(self, mock_conn) -> None:
        """Session should default to 'New Chat' title."""
        session_data = {
            "id": uuid4(),
            "user_id": uuid4(),
            "repository_id": uuid4(),
            "title": "New Chat",
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
        }
        mock_conn.fetchrow = AsyncMock(return_value=session_data)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.create_session(
                user_id=session_data["user_id"],
                repository_id=session_data["repository_id"],
            )

            assert session.title == "New Chat"

    @pytest.mark.asyncio
    async def test_list_sessions(self, mock_conn, sample_session_row) -> None:
        """Should list paginated sessions for user."""
        mock_conn.fetchval = AsyncMock(return_value=5)
        mock_conn.fetch = AsyncMock(return_value=[sample_session_row])

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            sessions, total = await service.list_sessions(
                user_id=sample_session_row["user_id"],
                page=1,
                per_page=20,
            )

            assert total == 5
            assert len(sessions) == 1
            assert isinstance(sessions[0], ChatSession)

    @pytest.mark.asyncio
    async def test_list_sessions_empty(self, mock_conn) -> None:
        """Should return empty list when no sessions."""
        mock_conn.fetchval = AsyncMock(return_value=0)
        mock_conn.fetch = AsyncMock(return_value=[])

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            sessions, total = await service.list_sessions(
                user_id=uuid4(),
                page=1,
                per_page=20,
            )

            assert total == 0
            assert len(sessions) == 0

    @pytest.mark.asyncio
    async def test_get_session(self, mock_conn, sample_session_row) -> None:
        """Should get session by ID."""
        mock_conn.fetchrow = AsyncMock(return_value=sample_session_row)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.get_session(sample_session_row["id"])

            assert session is not None
            assert session.id == sample_session_row["id"]

    @pytest.mark.asyncio
    async def test_get_session_not_found(self, mock_conn) -> None:
        """Should return None when session not found."""
        mock_conn.fetchrow = AsyncMock(return_value=None)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.get_session(uuid4())

            assert session is None

    @pytest.mark.asyncio
    async def test_get_session_with_user_validation(self, mock_conn, sample_session_row) -> None:
        """Should validate user ownership when user_id provided."""
        mock_conn.fetchrow = AsyncMock(return_value=sample_session_row)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.get_session(
                sample_session_row["id"],
                user_id=sample_session_row["user_id"],
            )

            assert session is not None
            # Verify query includes user_id
            call_args = mock_conn.fetchrow.call_args
            assert sample_session_row["user_id"] in call_args[0]

    @pytest.mark.asyncio
    async def test_update_session_title(self, mock_conn, sample_session_row) -> None:
        """Should update session title."""
        updated_row = {**sample_session_row, "title": "Updated Title"}
        mock_conn.fetchrow = AsyncMock(return_value=updated_row)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.update_session_title(
                sample_session_row["id"],
                "Updated Title",
            )

            assert session is not None
            assert session.title == "Updated Title"

    @pytest.mark.asyncio
    async def test_delete_session(self, mock_conn) -> None:
        """Should delete session."""
        mock_conn.execute = AsyncMock(return_value="DELETE 1")

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            result = await service.delete_session(uuid4(), uuid4())

            assert result is True

    @pytest.mark.asyncio
    async def test_delete_session_not_found(self, mock_conn) -> None:
        """Should return False when session not found."""
        mock_conn.execute = AsyncMock(return_value="DELETE 0")

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            result = await service.delete_session(uuid4(), uuid4())

            assert result is False


class AsyncContextManagerMock:
    """Mock async context manager for transaction support."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        return None


class TestChatMessageCRUD:
    """Tests for chat message CRUD operations."""

    @pytest.fixture
    def mock_conn(self):
        """Create mock database connection with transaction support."""
        conn = AsyncMock()
        # Override transaction to return a proper async context manager
        conn.transaction = MagicMock(return_value=AsyncContextManagerMock())
        return conn

    @pytest.fixture
    def sample_message_row(self):
        """Create sample message data."""
        return {
            "id": uuid4(),
            "session_id": uuid4(),
            "role": "user",
            "content": "Hello, how does authentication work?",
            "context": None,
            "created_at": datetime.now(UTC),
        }

    @pytest.mark.asyncio
    async def test_add_message_user(self, mock_conn, sample_message_row) -> None:
        """Should add user message to session."""
        mock_conn.fetchval = AsyncMock(return_value=5)  # Message count
        mock_conn.fetchrow = AsyncMock(return_value=sample_message_row)
        mock_conn.execute = AsyncMock()

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            message = await service.add_message(
                session_id=sample_message_row["session_id"],
                role=MessageRole.USER,
                content="Hello, how does authentication work?",
            )

            assert message.role == MessageRole.USER
            assert message.content == "Hello, how does authentication work?"

    @pytest.mark.asyncio
    async def test_add_message_assistant(self, mock_conn) -> None:
        """Should add assistant message to session."""
        message_row = {
            "id": uuid4(),
            "session_id": uuid4(),
            "role": "assistant",
            "content": "Authentication is handled in the auth/ directory...",
            "context": None,
            "created_at": datetime.now(UTC),
        }
        mock_conn.fetchval = AsyncMock(return_value=5)
        mock_conn.fetchrow = AsyncMock(return_value=message_row)
        mock_conn.execute = AsyncMock()

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            message = await service.add_message(
                session_id=message_row["session_id"],
                role=MessageRole.ASSISTANT,
                content="Authentication is handled in the auth/ directory...",
            )

            assert message.role == MessageRole.ASSISTANT

    @pytest.mark.asyncio
    async def test_add_message_with_context(self, mock_conn) -> None:
        """Should add message with file context."""
        context_data = [
            {"file_path": "src/auth/login.ts", "content": "export function login...", "start_line": 1, "end_line": 50}
        ]
        message_row = {
            "id": uuid4(),
            "session_id": uuid4(),
            "role": "assistant",
            "content": "Here's the login function...",
            "context": context_data,
            "created_at": datetime.now(UTC),
        }
        mock_conn.fetchval = AsyncMock(return_value=5)
        mock_conn.fetchrow = AsyncMock(return_value=message_row)
        mock_conn.execute = AsyncMock()

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            context = [FileContext(file_path="src/auth/login.ts", content="export function login...")]
            message = await service.add_message(
                session_id=message_row["session_id"],
                role=MessageRole.ASSISTANT,
                content="Here's the login function...",
                context=context,
            )

            assert message.context is not None
            assert len(message.context) == 1
            assert message.context[0].file_path == "src/auth/login.ts"

    @pytest.mark.asyncio
    async def test_add_message_exceeds_limit(self, mock_conn) -> None:
        """Should raise error when message limit reached."""
        mock_conn.fetchval = AsyncMock(return_value=MAX_MESSAGES_PER_SESSION)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()

            with pytest.raises(ValueError, match="maximum message limit"):
                await service.add_message(
                    session_id=uuid4(),
                    role=MessageRole.USER,
                    content="Test message",
                )

    @pytest.mark.asyncio
    async def test_get_messages(self, mock_conn, sample_message_row) -> None:
        """Should get messages for session."""
        mock_conn.fetch = AsyncMock(return_value=[sample_message_row])

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            messages = await service.get_messages(sample_message_row["session_id"])

            assert len(messages) == 1
            assert isinstance(messages[0], ChatMessage)

    @pytest.mark.asyncio
    async def test_get_messages_with_context(self, mock_conn) -> None:
        """Should parse context JSON when present."""
        context_data = [{"file_path": "src/main.py", "content": "def main():", "start_line": None, "end_line": None}]
        message_row = {
            "id": uuid4(),
            "session_id": uuid4(),
            "role": "assistant",
            "content": "Here's the main function",
            "context": context_data,
            "created_at": datetime.now(UTC),
        }
        mock_conn.fetch = AsyncMock(return_value=[message_row])

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            messages = await service.get_messages(message_row["session_id"])

            assert messages[0].context is not None
            assert isinstance(messages[0].context[0], FileContext)

    @pytest.mark.asyncio
    async def test_get_messages_pagination(self, mock_conn) -> None:
        """Should support pagination for messages."""
        messages_data = [
            {
                "id": uuid4(),
                "session_id": uuid4(),
                "role": "user",
                "content": f"Message {i}",
                "context": None,
                "created_at": datetime.now(UTC),
            }
            for i in range(5)
        ]
        mock_conn.fetch = AsyncMock(return_value=messages_data)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            messages = await service.get_messages(
                uuid4(),
                limit=5,
                offset=10,
            )

            assert len(messages) == 5
            # Verify pagination params were passed
            call_args = mock_conn.fetch.call_args[0]
            assert 5 in call_args  # limit
            assert 10 in call_args  # offset


class TestRecentMessagesForContext:
    """Tests for getting recent messages for Claude context."""

    @pytest.fixture
    def mock_conn(self):
        """Create mock database connection."""
        conn = AsyncMock()
        return conn

    @pytest.mark.asyncio
    async def test_get_recent_messages_for_context(self, mock_conn) -> None:
        """Should return formatted messages for Claude API."""
        # Note: DB returns DESC order (newest first), service reverses to chronological
        messages_data = [
            {"role": "assistant", "content": "This function handles authentication."},
            {"role": "user", "content": "What is this function?"},
        ]
        mock_conn.fetch = AsyncMock(return_value=messages_data)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            messages = await service.get_recent_messages_for_context(uuid4())

            assert len(messages) == 2
            # After reversal, should be in chronological order (oldest first)
            assert messages[0]["role"] == "user"
            assert messages[0]["content"] == "What is this function?"

    @pytest.mark.asyncio
    async def test_get_recent_messages_limit(self, mock_conn) -> None:
        """Should limit to MESSAGE_HISTORY_LIMIT messages."""
        mock_conn.fetch = AsyncMock(return_value=[])

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            await service.get_recent_messages_for_context(uuid4())

            # Verify the LIMIT parameter
            call_args = mock_conn.fetch.call_args[0]
            assert MESSAGE_HISTORY_LIMIT in call_args

    @pytest.mark.asyncio
    async def test_get_recent_messages_chronological_order(self, mock_conn) -> None:
        """Should return messages in chronological order (reversed from DESC)."""
        # DB returns DESC order (newest first)
        messages_data = [
            {"role": "assistant", "content": "Reply 2"},
            {"role": "user", "content": "Question 2"},
            {"role": "assistant", "content": "Reply 1"},
            {"role": "user", "content": "Question 1"},
        ]
        mock_conn.fetch = AsyncMock(return_value=messages_data)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            messages = await service.get_recent_messages_for_context(uuid4())

            # Should be reversed to chronological order
            assert messages[0]["content"] == "Question 1"
            assert messages[-1]["content"] == "Reply 2"


class TestMessageCount:
    """Tests for message counting."""

    @pytest.fixture
    def mock_conn(self):
        """Create mock database connection."""
        conn = AsyncMock()
        return conn

    @pytest.mark.asyncio
    async def test_count_messages(self, mock_conn) -> None:
        """Should return message count for session."""
        mock_conn.fetchval = AsyncMock(return_value=42)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            count = await service.count_messages(uuid4())

            assert count == 42

    @pytest.mark.asyncio
    async def test_count_messages_empty_session(self, mock_conn) -> None:
        """Should return 0 for empty session."""
        mock_conn.fetchval = AsyncMock(return_value=None)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            count = await service.count_messages(uuid4())

            assert count == 0


class TestPlanApprovalAtomicClaim:
    """Tests for atomic plan approval claim semantics."""

    @pytest.fixture
    def mock_conn(self):
        """Create mock database connection."""
        conn = AsyncMock()
        return conn

    @pytest.mark.asyncio
    async def test_mark_plan_approved_if_unset_claims_once(self, mock_conn) -> None:
        """Should set plan_approved only when flag is currently false."""
        session_id = uuid4()
        user_id = uuid4()
        row = {
            "id": session_id,
            "user_id": user_id,
            "repository_id": uuid4(),
            "title": "Test Chat",
            "created_at": datetime.now(UTC),
            "updated_at": datetime.now(UTC),
            "plan_approved": True,
            "plan_approved_at": datetime.now(UTC),
        }
        mock_conn.fetchrow = AsyncMock(return_value=row)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            session = await service.mark_plan_approved_if_unset(session_id, user_id)

            assert session is not None
            assert session.plan_approved is True

            sql = mock_conn.fetchrow.call_args[0][0]
            assert "plan_approved = FALSE" in sql

    @pytest.mark.asyncio
    async def test_mark_plan_approved_if_unset_returns_none_when_already_claimed(self, mock_conn) -> None:
        """Should return None when another request already claimed approval."""
        mock_conn.fetchrow = AsyncMock(return_value=None)

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__.return_value = mock_conn
            mock_get_db.return_value.__aexit__.return_value = None

            service = ChatService()
            result = await service.mark_plan_approved_if_unset(uuid4(), uuid4())

            assert result is None
