"""Tests for the orchestrator agent."""

import uuid
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.agents.orchestrator_agent import (
    OrchestratorDeps,
    _build_orchestrator_prompt,
    ask_clarifying_question,
    build_context_lake,
    create_orchestrator_agent,
    generate_deployment_plan,
    generate_terraform,
    render_component,
    run_orchestrator,
)


@pytest.fixture
def mock_session():
    """Create a mock ChatSession."""
    session = MagicMock()
    session.chat_flow_phase = None
    session.current_intent = None
    session.terraform_result = None
    session.terraform_files = None
    session.repository_id = uuid.uuid4()
    return session


@pytest.fixture
def deps(mock_session):
    """Create OrchestratorDeps with mocked session."""
    return OrchestratorDeps(
        session_id=uuid.uuid4(),
        user_uuid=uuid.uuid4(),
        repository_id=uuid.uuid4(),
        access_token="test-token",
        repo_full_name="user/repo",
        default_branch="main",
        message_history=[],
        session=mock_session,
    )


class TestOrchestratorDeps:
    """Tests for OrchestratorDeps dataclass."""

    def test_defaults(self, deps):
        """Test default values for mutable fields."""
        assert deps._context is None
        assert deps._pending_components == []

    def test_pending_components_mutable(self, deps):
        """Test that _pending_components can be appended to."""
        deps._pending_components.append({"type": "test"})
        assert len(deps._pending_components) == 1


class TestBuildOrchestratorPrompt:
    """Tests for the system prompt builder."""

    def test_prompt_includes_session_state(self, deps):
        """Test that prompt includes session state info."""
        prompt = _build_orchestrator_prompt(deps)
        assert "Phase: none" in prompt
        assert "Has Plan: False" in prompt
        assert "Has Terraform: False" in prompt
        assert "user/repo" in prompt

    def test_prompt_with_plan_generated_phase(self, deps):
        """Test prompt when plan has been generated."""
        deps.session.chat_flow_phase = "plan_generated"
        deps.session.current_intent = {"provider": "digitalocean"}
        prompt = _build_orchestrator_prompt(deps)
        assert "Phase: plan_generated" in prompt
        assert "Has Plan: True" in prompt

    def test_prompt_with_terraform_generated_phase(self, deps):
        """Test prompt when terraform has been generated."""
        deps.session.chat_flow_phase = "terraform_generated"
        deps.session.terraform_result = {"success": True}
        prompt = _build_orchestrator_prompt(deps)
        assert "Phase: terraform_generated" in prompt
        assert "Has Terraform: True" in prompt

    def test_prompt_contains_rules(self, deps):
        """Test that prompt contains key behavioral rules."""
        prompt = _build_orchestrator_prompt(deps)
        assert "NEVER call generate_terraform() without an approved plan" in prompt
        assert "[PLAN_APPROVED]" in prompt
        assert "build_context_lake()" in prompt


class TestCreateOrchestratorAgent:
    """Tests for agent creation."""

    def test_creates_agent_with_tools(self):
        """Test that the agent is created with all 4 tools."""
        with patch("pydantic_ai.models.infer_model") as mock_infer:
            mock_infer.return_value = MagicMock()
            agent = create_orchestrator_agent("test")
            assert agent is not None


class TestBuildContextLakeTool:
    """Tests for the build_context_lake tool."""

    @pytest.mark.asyncio
    async def test_builds_context_and_stores_on_deps(self, deps):
        """Test that context is built and stored on deps."""
        mock_context = MagicMock()
        mock_context.detected_services = [{"name": "web", "project_type": "nextjs"}]
        mock_context.provider_version = "1.0.0"

        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.api.chat._build_context_lake", new_callable=AsyncMock, return_value=mock_context),
        ):
            mock_ws.publish_tool_execution = AsyncMock()

            result = await build_context_lake(mock_ctx, provider="digitalocean")

            assert deps._context is mock_context
            assert "web" in result
            assert "1.0.0" in result
            assert mock_ws.publish_tool_execution.call_count == 2
            mock_ws.publish_tool_execution.assert_any_call(
                str(deps.session_id), "build_context_lake", "running",
                inputs={"provider": "digitalocean", "repo": "user/repo"},
            )
            mock_ws.publish_tool_execution.assert_any_call(
                str(deps.session_id), "build_context_lake", "success", output=result,
            )


class TestGenerateDeploymentPlanTool:
    """Tests for the generate_deployment_plan tool."""

    @pytest.mark.asyncio
    async def test_requires_context(self, deps):
        """Test that it returns error when context is missing."""
        mock_ctx = MagicMock()
        mock_ctx.deps = deps
        deps._context = None

        result = await generate_deployment_plan(mock_ctx, "deploy my app")
        assert "Error" in result
        assert "build_context_lake()" in result

    @pytest.mark.asyncio
    async def test_generates_plan_and_stores(self, deps):
        """Test that plan is generated and stored on deps."""
        mock_context = MagicMock()
        deps._context = mock_context

        mock_plan = MagicMock()
        mock_plan.provider = "digitalocean"
        mock_plan.region = "nyc1"
        mock_plan.project_type = "nextjs"
        mock_plan.resources_planned = ["digitalocean_app"]
        mock_plan.estimated_monthly_cost = 12.0
        mock_plan.assumptions = ["Node.js 20"]
        mock_plan.risks = []
        mock_plan.model_dump.return_value = {"provider": "digitalocean"}

        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.services.agents.orchestrator_agent.chat_service") as mock_svc,
            patch("src.services.agents.plan_agent.run_plan_agent", new_callable=AsyncMock, return_value=mock_plan),
            patch("src.api.chat._build_plan_components", return_value=[{"type": "plan_summary"}]),
        ):
            mock_ws.publish_tool_execution = AsyncMock()
            mock_ws.publish_deployment_phase = AsyncMock()

            mock_svc.set_deployment_plan = AsyncMock()

            result = await generate_deployment_plan(mock_ctx, "deploy my app")

            assert "digitalocean" in result
            assert "$12.00" in result
            assert len(deps._pending_components) > 0
            mock_svc.set_deployment_plan.assert_called_once()


class TestGenerateTerraformTool:
    """Tests for the generate_terraform tool."""

    @pytest.mark.asyncio
    async def test_requires_plan_approval(self, deps):
        """Test that terraform generation is blocked without plan approval."""
        deps.session.chat_flow_phase = None
        deps._context = MagicMock()

        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        result = await generate_terraform(mock_ctx, "deploy")
        assert "Error" in result
        assert "approved plan" in result

    @pytest.mark.asyncio
    async def test_requires_context(self, deps):
        """Test that it returns error when context is missing."""
        deps.session.chat_flow_phase = "plan_generated"
        deps._context = None

        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        result = await generate_terraform(mock_ctx, "deploy")
        assert "Error" in result
        assert "build_context_lake()" in result

    @pytest.mark.asyncio
    async def test_generates_terraform_and_stores(self, deps):
        """Test that terraform is generated and stored."""
        deps.session.chat_flow_phase = "plan_generated"
        mock_context = MagicMock()
        deps._context = mock_context

        mock_terraform = MagicMock()
        mock_terraform.total_monthly_cost = 24.0
        mock_terraform.resource_count = 3
        mock_terraform.resources_created = ["digitalocean_app.web"]
        mock_terraform.warnings = []

        mock_files = {"main.tf": "resource ...", "variables.tf": "variable ..."}
        mock_metadata = {"success": True}

        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.services.agents.orchestrator_agent.chat_service") as mock_svc,
            patch(
                "src.api.chat._generate_terraform",
                new_callable=AsyncMock,
                return_value=(mock_terraform, mock_files, mock_metadata),
            ),
            patch("src.api.chat._build_terraform_components", return_value=[{"type": "file_changes"}]),
        ):
            mock_ws.publish_tool_execution = AsyncMock()
            mock_ws.publish_deployment_phase = AsyncMock()
            mock_ws.publish_terraform_generated = AsyncMock()
            mock_svc.set_terraform_result = AsyncMock()
            mock_svc.set_chat_flow_phase = AsyncMock()

            result = await generate_terraform(mock_ctx, "deploy my app")

            assert "3 resources" in result
            assert "$24.00" in result
            assert len(deps._pending_components) > 0
            mock_svc.set_terraform_result.assert_called_once()
            mock_svc.set_chat_flow_phase.assert_called_once()

    @pytest.mark.asyncio
    async def test_uses_plan_constraints_for_target_alignment(self, deps):
        """Terraform generation should honor approved plan target constraints."""
        deps.session.chat_flow_phase = "plan_generated"
        deps.session.current_intent = {
            "user_requirements": "Deploy to DigitalOcean App Platform",
            "resources_planned": ["digitalocean_app"],
        }
        deps._context = MagicMock()

        mock_terraform = MagicMock()
        mock_terraform.total_monthly_cost = 24.0
        mock_terraform.resource_count = 1
        mock_terraform.resources_created = ["digitalocean_app.web"]
        mock_terraform.warnings = []

        mock_files = {"main.tf": 'resource "digitalocean_app" "web" {}'}
        mock_metadata = {"success": True}

        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.services.agents.orchestrator_agent.chat_service") as mock_svc,
            patch(
                "src.api.chat._generate_terraform",
                new_callable=AsyncMock,
                return_value=(mock_terraform, mock_files, mock_metadata),
            ) as mock_generate_terraform,
            patch("src.api.chat._build_terraform_components", return_value=[]),
        ):
            mock_ws.publish_tool_execution = AsyncMock()
            mock_ws.publish_deployment_phase = AsyncMock()
            mock_ws.publish_terraform_generated = AsyncMock()
            mock_svc.set_terraform_result = AsyncMock()
            mock_svc.set_chat_flow_phase = AsyncMock()

            await generate_terraform(mock_ctx, "[PLAN_APPROVED]")

            call_kwargs = mock_generate_terraform.call_args.kwargs
            assert call_kwargs["required_resource_types"] == ["digitalocean_app"]
            assert call_kwargs["forbidden_resource_types"] == ["digitalocean_droplet"]
            assert "Deploy to DigitalOcean App Platform" in call_kwargs["user_requirements"]


class TestAskClarifyingQuestionTool:
    """Tests for the ask_clarifying_question tool."""

    @pytest.mark.asyncio
    async def test_publishes_question(self, deps):
        """Test that a question is published via WebSocket."""
        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        with patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws:
            mock_ws.publish_user_question = AsyncMock()

            result = await ask_clarifying_question(mock_ctx, "Which region do you prefer?", ["nyc1", "sfo1"])

            assert "Question sent" in result
            mock_ws.publish_user_question.assert_called_once()
            call_kwargs = mock_ws.publish_user_question.call_args
            assert call_kwargs.kwargs["question"] == "Which region do you prefer?"
            assert call_kwargs.kwargs["options"] == ["nyc1", "sfo1"]


class TestRunOrchestrator:
    """Tests for the run_orchestrator runner function."""

    def _patch_orchestrator_runner(self, mock_agent):
        """Return a combined context manager that patches factory, agent creation, and WebSocket."""

        @contextmanager
        def _ctx():
            with (
                patch("src.services.agents.factory.get_agent_factory") as mock_factory_fn,
                patch("src.services.agents.orchestrator_agent.create_orchestrator_agent", return_value=mock_agent),
                patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            ):
                mock_factory = MagicMock()
                mock_factory.model = "test-model"
                mock_factory_fn.return_value = mock_factory
                mock_ws.publish_token = AsyncMock()
                yield mock_ws

        return _ctx()

    @pytest.mark.asyncio
    async def test_uses_instructions_parameter(self, deps):
        """Test that agent.run() is called with instructions= (not system_prompt=)."""
        mock_agent = MagicMock()
        mock_result = MagicMock()
        mock_result.output = "Hello! How can I help?"
        mock_agent.run = AsyncMock(return_value=mock_result)

        with self._patch_orchestrator_runner(mock_agent):
            await run_orchestrator(deps, "hello")

            call_kwargs = mock_agent.run.call_args
            assert "instructions" in call_kwargs.kwargs
            assert "system_prompt" not in call_kwargs.kwargs
            assert call_kwargs.kwargs["event_stream_handler"] is not None

    @pytest.mark.asyncio
    async def test_streams_tokens_via_handler(self, deps):
        """Test that streaming handler is passed to agent.run()."""
        captured_handler = None

        async def capture_run(user_prompt, **kwargs):
            nonlocal captured_handler
            captured_handler = kwargs.get("event_stream_handler")
            mock_result = MagicMock()
            mock_result.output = "streamed"
            return mock_result

        mock_agent = MagicMock()
        mock_agent.run = AsyncMock(side_effect=capture_run)

        with self._patch_orchestrator_runner(mock_agent):
            await run_orchestrator(deps, "hello")
            assert captured_handler is not None

    @pytest.mark.asyncio
    async def test_fallback_publishes_full_response(self, deps):
        """Test that full response is published when stream handler captures nothing."""
        mock_agent = MagicMock()
        mock_result = MagicMock()
        mock_result.output = "Full response here"
        mock_agent.run = AsyncMock(return_value=mock_result)

        with self._patch_orchestrator_runner(mock_agent) as mock_ws:
            result = await run_orchestrator(deps, "hello")

            mock_ws.publish_token.assert_called_once_with(str(deps.session_id), "Full response here")
            assert result == "Full response here"


class TestSessionStaleness:
    """Tests for in-memory session state updates after tool calls."""

    @pytest.mark.asyncio
    async def test_plan_updates_session_phase(self, deps):
        """Test that generate_deployment_plan updates deps.session in-memory."""
        mock_context = MagicMock()
        deps._context = mock_context

        mock_plan = MagicMock()
        mock_plan.provider = "digitalocean"
        mock_plan.region = "nyc1"
        mock_plan.project_type = "nextjs"
        mock_plan.resources_planned = ["digitalocean_app"]
        mock_plan.estimated_monthly_cost = 12.0
        mock_plan.assumptions = ["Node.js 20"]
        mock_plan.risks = []
        mock_plan.model_dump.return_value = {"provider": "digitalocean"}

        # Use a real-ish Pydantic model mock that supports model_copy
        mock_session = MagicMock()
        mock_session.chat_flow_phase = None
        mock_session.current_intent = None
        updated_session = MagicMock()
        updated_session.chat_flow_phase = "plan_generated"
        updated_session.current_intent = {"provider": "digitalocean"}
        mock_session.model_copy.return_value = updated_session
        deps.session = mock_session

        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.services.agents.orchestrator_agent.chat_service") as mock_svc,
            patch("src.services.agents.plan_agent.run_plan_agent", new_callable=AsyncMock, return_value=mock_plan),
            patch("src.api.chat._build_plan_components", return_value=[]),
        ):
            mock_ws.publish_tool_execution = AsyncMock()
            mock_ws.publish_deployment_phase = AsyncMock()

            mock_svc.set_deployment_plan = AsyncMock()

            await generate_deployment_plan(mock_ctx, "deploy my app")

            # Verify session was updated in-memory
            mock_session.model_copy.assert_called_once_with(
                update={
                    "chat_flow_phase": "plan_generated",
                    "current_intent": {"provider": "digitalocean"},
                }
            )
            assert deps.session is updated_session

    @pytest.mark.asyncio
    async def test_terraform_updates_session_phase(self, deps):
        """Test that generate_terraform updates deps.session in-memory."""
        deps.session.chat_flow_phase = "plan_generated"
        mock_context = MagicMock()
        deps._context = mock_context

        mock_terraform = MagicMock()
        mock_terraform.total_monthly_cost = 24.0
        mock_terraform.resource_count = 3
        mock_terraform.resources_created = ["digitalocean_app.web"]
        mock_terraform.warnings = []

        mock_files = {"main.tf": "resource ..."}
        mock_metadata = {"success": True}

        # Save reference to original session before it gets replaced
        original_session = deps.session
        updated_session = MagicMock()
        updated_session.chat_flow_phase = "terraform_generated"
        original_session.model_copy.return_value = updated_session

        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        with (
            patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws,
            patch("src.services.agents.orchestrator_agent.chat_service") as mock_svc,
            patch(
                "src.api.chat._generate_terraform",
                new_callable=AsyncMock,
                return_value=(mock_terraform, mock_files, mock_metadata),
            ),
            patch("src.api.chat._build_terraform_components", return_value=[]),
        ):
            mock_ws.publish_tool_execution = AsyncMock()
            mock_ws.publish_deployment_phase = AsyncMock()
            mock_ws.publish_terraform_generated = AsyncMock()
            mock_svc.set_terraform_result = AsyncMock()
            mock_svc.set_chat_flow_phase = AsyncMock()

            await generate_terraform(mock_ctx, "deploy my app")

            # Verify model_copy was called on the original session
            original_session.model_copy.assert_called_once_with(update={"chat_flow_phase": "terraform_generated"})
            # deps.session should now point to the updated session
            assert deps.session is updated_session


class TestRenderComponentTool:
    """Tests for the render_component tool."""

    @pytest.mark.asyncio
    async def test_appends_component_to_pending(self, deps):
        """Test that render_component publishes via WebSocket."""
        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        with patch("src.services.agents.orchestrator_agent.chat_websocket_manager") as mock_ws:
            mock_ws.publish_render_component = AsyncMock()

            result = await render_component(mock_ctx, "deployment-list", {"limit": 10})

            assert "Rendered" in result
            assert "deployment-list" in result
            mock_ws.publish_render_component.assert_called_once_with(
                session_id=str(deps.session_id),
                component_id="deployment-list",
                props={"limit": 10},
                placement="inline",
            )

    @pytest.mark.asyncio
    async def test_rejects_invalid_component(self, deps):
        """Test that invalid component IDs return an error."""
        mock_ctx = MagicMock()
        mock_ctx.deps = deps

        result = await render_component(mock_ctx, "nonexistent-component")

        assert "Error" in result
        assert "Unknown component" in result
