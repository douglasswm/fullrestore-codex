"""Tests for agent base classes."""

from datetime import datetime

from src.services.agents.base import (
    AgentConfig,
    AgentDeps,
    AgentPhase,
    AgentState,
)


class TestAgentPhase:
    """Tests for AgentPhase enum."""

    def test_all_phases_defined(self):
        """Test that all expected phases are defined."""
        phases = [p.value for p in AgentPhase]

        assert "INITIALIZING" in phases
        assert "ANALYZING" in phases
        assert "GENERATING" in phases
        assert "VALIDATING" in phases
        assert "EXECUTING" in phases
        assert "COMPLETED" in phases
        assert "FAILED" in phases

    def test_phases_are_strings(self):
        """Test that phases are string enum values."""
        for phase in AgentPhase:
            assert isinstance(phase.value, str)


class TestAgentDeps:
    """Tests for AgentDeps base class."""

    def test_default_mode_is_plan(self):
        """Test that default mode is PLAN."""
        deps = AgentDeps(session_id="test-session")

        assert deps.mode == "PLAN"

    def test_mode_can_be_apply(self):
        """Test that mode can be set to APPLY."""
        deps = AgentDeps(session_id="test-session", mode="APPLY")

        assert deps.mode == "APPLY"

    def test_optional_fields_default_to_none(self):
        """Test that optional fields default to None."""
        deps = AgentDeps(session_id="test-session")

        assert deps.user_id is None
        assert deps.deployment_id is None

    def test_get_baml_client_lazy_loads(self):
        """Test that BAML client is lazy loaded."""
        deps = AgentDeps(session_id="test-session")

        # First call should load the client
        client = deps.get_baml_client()

        # Should return the same client on subsequent calls
        assert client is deps.get_baml_client()

    def test_extra_fields_allowed(self):
        """Test that extra fields are allowed (for subclasses)."""
        # This should not raise
        deps = AgentDeps(
            session_id="test-session",
            custom_field="custom_value",  # Extra field
        )

        assert deps.session_id == "test-session"


class TestAgentState:
    """Tests for AgentState class."""

    def test_default_state(self):
        """Test default state values."""
        state = AgentState()

        assert state.phase == AgentPhase.INITIALIZING
        assert state.iteration == 0
        assert state.tool_calls == []
        assert state.errors == []
        assert state.completed_at is None

    def test_started_at_is_set(self):
        """Test that started_at is automatically set."""
        state = AgentState()

        assert state.started_at is not None
        assert isinstance(state.started_at, datetime)

    def test_add_tool_call(self):
        """Test adding a tool call record."""
        state = AgentState()

        state.add_tool_call(
            tool_name="test_tool",
            inputs={"key": "value"},
            output="result",
            success=True,
        )

        assert len(state.tool_calls) == 1
        assert state.tool_calls[0]["tool"] == "test_tool"
        assert state.tool_calls[0]["inputs"] == {"key": "value"}
        assert state.tool_calls[0]["success"] is True

    def test_add_tool_call_truncates_output(self):
        """Test that long outputs are truncated."""
        state = AgentState()
        long_output = "x" * 2000

        state.add_tool_call(
            tool_name="test_tool",
            inputs={},
            output=long_output,
        )

        assert len(state.tool_calls[0]["output"]) <= 1000

    def test_add_error(self):
        """Test adding an error."""
        state = AgentState()

        state.add_error("Something went wrong")

        assert len(state.errors) == 1
        assert state.errors[0] == "Something went wrong"

    def test_mark_completed(self):
        """Test marking state as completed."""
        state = AgentState()

        state.mark_completed()

        assert state.phase == AgentPhase.COMPLETED
        assert state.completed_at is not None

    def test_mark_failed(self):
        """Test marking state as failed."""
        state = AgentState()

        state.mark_failed("Fatal error")

        assert state.phase == AgentPhase.FAILED
        assert state.completed_at is not None
        assert "Fatal error" in state.errors


class TestAgentConfig:
    """Tests for AgentConfig class."""

    def test_default_config(self):
        """Test default configuration values."""
        config = AgentConfig()

        assert config.max_iterations == 10
        assert config.max_tool_calls == 20
        assert config.timeout_seconds == 300
        assert config.retry_on_validation_error is True
        assert config.max_retries == 3

    def test_streaming_config_defaults(self):
        """Test streaming configuration defaults."""
        config = AgentConfig()

        assert config.stream_tool_calls is True
        assert config.stream_text is True

    def test_logging_config_defaults(self):
        """Test logging configuration defaults."""
        config = AgentConfig()

        assert config.log_tool_calls is True
        assert config.log_prompts is False  # Disabled by default for security

    def test_custom_config(self):
        """Test custom configuration values."""
        config = AgentConfig(
            max_iterations=5,
            max_tool_calls=10,
            timeout_seconds=60,
        )

        assert config.max_iterations == 5
        assert config.max_tool_calls == 10
        assert config.timeout_seconds == 60
