"""
Unit tests for Context Lake v2.0 chat integration.

Tests for:
- ChatSession terraform_result/terraform_files fields
- _row_to_session parsing of new JSONB fields
- _build_terraform_components frontend contract
- Chat message with components
"""

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.models.chat import (
    ChatMessage,
    ChatSession,
    MessageRole,
)
from src.services.chat_service import ChatService

# =========================================================================
# Fixtures
# =========================================================================


@pytest.fixture
def chat_service():
    """Fresh ChatService instance."""
    return ChatService()


@pytest.fixture
def sample_terraform_result():
    """Sample TerraformGenerationResult metadata dict."""
    return {
        "reasoning": "Using DigitalOcean Droplet in blr1 region for cost-effective hosting.",
        "estimated_cost": {"droplet": 6.0, "firewall": 0.0},
        "total_monthly_cost": 6.0,
        "resources_created": [
            "digitalocean_droplet.app",
            "digitalocean_firewall.app",
        ],
        "warnings": ["Droplet does not include backups"],
        "model_used": "sonnet",
        "generation_time_ms": 3200,
    }


@pytest.fixture
def sample_terraform_files():
    """Sample generated Terraform files dict."""
    return {
        "main_tf": 'resource "digitalocean_droplet" "app" {\n  name   = "app"\n  region = "blr1"\n  size   = "s-1vcpu-1gb"\n  image  = "ubuntu-22-04-x64"\n}',
        "variables_tf": 'variable "do_token" {\n  type = string\n}',
        "outputs_tf": 'output "droplet_ip" {\n  value = digitalocean_droplet.app.ipv4_address\n}',
        "provider_tf": 'terraform {\n  required_providers {\n    digitalocean = {\n      source  = "digitalocean/digitalocean"\n      version = "~> 2.0"\n    }\n  }\n}',
    }


@pytest.fixture
def mock_db_row():
    """Create a mock database row (asyncpg Record-like dict)."""
    session_id = uuid4()
    user_id = uuid4()
    now = datetime.now(UTC)
    return {
        "id": session_id,
        "user_id": user_id,
        "repository_id": uuid4(),
        "title": "Deploy to DigitalOcean",
        "created_at": now,
        "updated_at": now,
        "selected_repository_ids": None,
        "active_deployment_id": None,
        "agent_mode": "PLAN",
        "current_intent": None,
        "target_repository": "owner/repo",
        "plan_approved": False,
        "plan_approved_at": None,
        "terraform_result": None,
        "terraform_files": None,
    }


# =========================================================================
# ChatSession Model Tests
# =========================================================================


class TestChatSessionModel:
    """Test ChatSession Pydantic model with Context Lake v2 fields."""

    def test_session_has_terraform_result_field(self):
        """ChatSession should have terraform_result field."""
        session = ChatSession(
            id=uuid4(),
            user_id=uuid4(),
            title="Test",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        assert session.terraform_result is None

    def test_session_has_terraform_files_field(self):
        """ChatSession should have terraform_files field."""
        session = ChatSession(
            id=uuid4(),
            user_id=uuid4(),
            title="Test",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        assert session.terraform_files is None

    def test_session_stores_terraform_result(self, sample_terraform_result):
        """ChatSession should accept and store terraform_result."""
        session = ChatSession(
            id=uuid4(),
            user_id=uuid4(),
            title="Test",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            terraform_result=sample_terraform_result,
        )
        assert session.terraform_result["reasoning"] == sample_terraform_result["reasoning"]
        assert session.terraform_result["total_monthly_cost"] == 6.0

    def test_session_stores_terraform_files(self, sample_terraform_files):
        """ChatSession should accept and store terraform_files."""
        session = ChatSession(
            id=uuid4(),
            user_id=uuid4(),
            title="Test",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            terraform_files=sample_terraform_files,
        )
        assert "main_tf" in session.terraform_files
        assert "digitalocean_droplet" in session.terraform_files["main_tf"]


class TestChatMessageModel:
    """Test ChatMessage model with components field."""

    def test_message_has_components_field(self):
        """ChatMessage should have components field."""
        msg = ChatMessage(
            id=uuid4(),
            session_id=uuid4(),
            role=MessageRole.ASSISTANT,
            content="Here is your deployment plan.",
            created_at=datetime.now(UTC),
        )
        assert msg.components is None

    def test_message_stores_components(self):
        """ChatMessage should accept and store Neo-style components."""
        components = [
            {
                "type": "plan_summary",
                "provider": "digitalocean",
                "resource_count": 2,
                "estimated_cost": {"monthly": 6.0},
            },
            {
                "type": "approval_gate",
                "status": "pending",
            },
        ]
        msg = ChatMessage(
            id=uuid4(),
            session_id=uuid4(),
            role=MessageRole.ASSISTANT,
            content="Here is your deployment plan.",
            components=components,
            created_at=datetime.now(UTC),
        )
        assert len(msg.components) == 2
        assert msg.components[0]["type"] == "plan_summary"
        assert msg.components[1]["type"] == "approval_gate"


# =========================================================================
# _row_to_session Tests
# =========================================================================


class TestRowToSession:
    """Test _row_to_session parsing of Context Lake v2 fields."""

    def test_parses_terraform_result_as_dict(self, chat_service, mock_db_row, sample_terraform_result):
        """When terraform_result is already a dict (asyncpg JSONB), parse directly."""
        mock_db_row["terraform_result"] = sample_terraform_result
        session = chat_service._row_to_session(mock_db_row)

        assert session.terraform_result is not None
        assert session.terraform_result["reasoning"] == sample_terraform_result["reasoning"]
        assert session.terraform_result["total_monthly_cost"] == 6.0

    def test_parses_terraform_result_as_string(self, chat_service, mock_db_row, sample_terraform_result):
        """When terraform_result is a JSON string (double-encoded), parse it."""
        mock_db_row["terraform_result"] = json.dumps(sample_terraform_result)
        session = chat_service._row_to_session(mock_db_row)

        assert session.terraform_result is not None
        assert session.terraform_result["reasoning"] == sample_terraform_result["reasoning"]

    def test_parses_terraform_files_as_dict(self, chat_service, mock_db_row, sample_terraform_files):
        """When terraform_files is already a dict, parse directly."""
        mock_db_row["terraform_files"] = sample_terraform_files
        session = chat_service._row_to_session(mock_db_row)

        assert session.terraform_files is not None
        assert "main_tf" in session.terraform_files

    def test_parses_terraform_files_as_string(self, chat_service, mock_db_row, sample_terraform_files):
        """When terraform_files is a JSON string, parse it."""
        mock_db_row["terraform_files"] = json.dumps(sample_terraform_files)
        session = chat_service._row_to_session(mock_db_row)

        assert session.terraform_files is not None
        assert "main_tf" in session.terraform_files

    def test_handles_none_terraform_fields(self, chat_service, mock_db_row):
        """None values for terraform fields should remain None."""
        mock_db_row["terraform_result"] = None
        mock_db_row["terraform_files"] = None
        session = chat_service._row_to_session(mock_db_row)

        assert session.terraform_result is None
        assert session.terraform_files is None

    def test_handles_malformed_terraform_result_json(self, chat_service, mock_db_row):
        """Malformed JSON for terraform_result should gracefully return None."""
        mock_db_row["terraform_result"] = "{invalid json"
        session = chat_service._row_to_session(mock_db_row)

        assert session.terraform_result is None

    def test_handles_malformed_terraform_files_json(self, chat_service, mock_db_row):
        """Malformed JSON for terraform_files should gracefully return None."""
        mock_db_row["terraform_files"] = "not valid json {{"
        session = chat_service._row_to_session(mock_db_row)

        assert session.terraform_files is None


# =========================================================================
# _build_terraform_components Contract Tests
# =========================================================================


class TestBuildTerraformComponents:
    """Test that _build_terraform_components output matches frontend TypeScript interfaces.

    The frontend expects these interfaces (from services/chat.ts):
    - PlanSummaryComponent: {type, provider, resource_count, estimated_cost: {monthly, hourly?}, warnings?}
    - FileChangesComponent: {type, files: [{path, content, language?, change_type?}], total_lines?}
    - ResourcePreviewComponent: {type, resources: [{type, name, provider, estimated_cost?}], total_cost?}
    - ApprovalGateComponent: {type, status}
    - ThoughtTrailComponent: {type, reasoning, steps?}
    """

    @pytest.fixture
    def mock_terraform_output(self):
        """Mock TerraformOutput with required fields."""
        tf = MagicMock()
        tf.total_monthly_cost = 6.0
        tf.resource_count = 2
        tf.resources_created = [
            "digitalocean_droplet.app",
            "digitalocean_firewall.app",
        ]
        tf.warnings = ["No backups configured"]
        tf.reasoning = "Selected blr1 region for low latency"
        return tf

    @pytest.fixture
    def terraform_files(self):
        return {
            "main_tf": 'resource "digitalocean_droplet" "app" {\n  name = "app"\n}',
            "variables_tf": 'variable "do_token" {\n  type = string\n}',
        }

    def test_components_are_list(self, mock_terraform_output, terraform_files):
        """Should return a list of component dicts."""
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(mock_terraform_output, terraform_files)
        assert isinstance(components, list)
        assert len(components) >= 4  # plan_summary, file_changes, resource_preview, approval_gate

    def test_plan_summary_matches_frontend_interface(self, mock_terraform_output, terraform_files):
        """plan_summary component should match PlanSummaryComponent TypeScript interface."""
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(mock_terraform_output, terraform_files)
        plan_summary = next(c for c in components if c["type"] == "plan_summary")

        # Required fields per frontend interface
        assert plan_summary["type"] == "plan_summary"
        assert isinstance(plan_summary["provider"], str)
        assert isinstance(plan_summary["resource_count"], int)

        # estimated_cost must be object with monthly field (not a raw number)
        assert isinstance(plan_summary["estimated_cost"], dict)
        assert "monthly" in plan_summary["estimated_cost"]
        assert isinstance(plan_summary["estimated_cost"]["monthly"], float)

        # warnings is optional but should be list if present
        if "warnings" in plan_summary:
            assert isinstance(plan_summary["warnings"], list)

    def test_file_changes_matches_frontend_interface(self, mock_terraform_output, terraform_files):
        """file_changes component should match FileChangesComponent TypeScript interface."""
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(mock_terraform_output, terraform_files)
        file_changes = next(c for c in components if c["type"] == "file_changes")

        assert file_changes["type"] == "file_changes"
        assert isinstance(file_changes["files"], list)
        assert len(file_changes["files"]) == 2

        # Each file must match FileChange interface: {path, content, language?, change_type?}
        for file in file_changes["files"]:
            assert "path" in file, f"Missing 'path' field, got keys: {file.keys()}"
            assert "content" in file, f"Missing 'content' field, got keys: {file.keys()}"
            assert isinstance(file["path"], str)
            assert isinstance(file["content"], str)

            # Should NOT have old field names
            assert "filename" not in file, "'filename' is legacy, should be 'path'"
            assert "status" not in file, "'status' is legacy, should be 'change_type'"
            assert "preview" not in file, "'preview' is legacy, should be 'content'"

        # Verify total_lines key (not legacy total_files)
        if "total_lines" in file_changes:
            assert isinstance(file_changes["total_lines"], int)
        assert "total_files" not in file_changes, "'total_files' is legacy, should be 'total_lines'"

    def test_resource_preview_matches_frontend_interface(self, mock_terraform_output, terraform_files):
        """resource_preview component should match ResourcePreviewComponent TypeScript interface."""
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(mock_terraform_output, terraform_files)
        resource_preview = next(c for c in components if c["type"] == "resource_preview")

        assert resource_preview["type"] == "resource_preview"
        assert isinstance(resource_preview["resources"], list)

        # Each resource must match: {type, name, provider, estimated_cost?}
        for resource in resource_preview["resources"]:
            assert "type" in resource
            assert "name" in resource
            assert "provider" in resource
            assert isinstance(resource["provider"], str)

    def test_approval_gate_matches_frontend_interface(self, mock_terraform_output, terraform_files):
        """approval_gate component should match ApprovalGateComponent TypeScript interface."""
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(mock_terraform_output, terraform_files)
        approval_gate = next(c for c in components if c["type"] == "approval_gate")

        assert approval_gate["type"] == "approval_gate"
        assert approval_gate["status"] in ("pending", "approved", "rejected")

    def test_thought_trail_included_when_reasoning_present(self, mock_terraform_output, terraform_files):
        """thought_trail component should be included when reasoning exists."""
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(mock_terraform_output, terraform_files)
        thought_trail = next((c for c in components if c["type"] == "thought_trail"), None)

        assert thought_trail is not None
        assert thought_trail["type"] == "thought_trail"
        assert isinstance(thought_trail["reasoning"], str)
        assert len(thought_trail["reasoning"]) > 0

    def test_thought_trail_excluded_when_no_reasoning(self, mock_terraform_output, terraform_files):
        """thought_trail component should be excluded when reasoning is empty."""
        from src.api.chat import _build_terraform_components

        mock_terraform_output.reasoning = ""
        components = _build_terraform_components(mock_terraform_output, terraform_files)
        thought_trail = next((c for c in components if c["type"] == "thought_trail"), None)

        assert thought_trail is None

    def test_file_content_is_full_not_preview(self, mock_terraform_output, terraform_files):
        """File content should be the full HCL content, not a truncated preview."""
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(mock_terraform_output, terraform_files)
        file_changes = next(c for c in components if c["type"] == "file_changes")

        for file in file_changes["files"]:
            original = terraform_files[file["path"]]
            assert file["content"] == original, "File content should be the full original content"

    def test_resource_parsing_splits_type_and_name(self, mock_terraform_output, terraform_files):
        """Resources like 'digitalocean_droplet.app' should split into type and name."""
        from src.api.chat import _build_terraform_components

        components = _build_terraform_components(mock_terraform_output, terraform_files)
        resource_preview = next(c for c in components if c["type"] == "resource_preview")

        droplet = next(r for r in resource_preview["resources"] if r["name"] == "app" and "droplet" in r["type"])
        assert droplet["type"] == "digitalocean_droplet"
        assert droplet["name"] == "app"


# =========================================================================
# set_terraform_result Tests (Database Integration)
# =========================================================================


class TestSetTerraformResult:
    """Test set_terraform_result database method."""

    @pytest.mark.asyncio
    async def test_stores_result_and_files(self, chat_service, sample_terraform_result, sample_terraform_files):
        """set_terraform_result should store both result metadata and files."""
        session_id = uuid4()
        user_id = uuid4()
        now = datetime.now(UTC)

        expected_row = {
            "id": session_id,
            "user_id": user_id,
            "repository_id": None,
            "title": "Test Session",
            "created_at": now,
            "updated_at": now,
            "selected_repository_ids": None,
            "active_deployment_id": None,
            "agent_mode": "PLAN",
            "current_intent": None,
            "target_repository": "owner/repo",
            "plan_approved": False,
            "plan_approved_at": None,
            "terraform_result": sample_terraform_result,
            "terraform_files": sample_terraform_files,
        }

        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = expected_row

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=False)

            session = await chat_service.set_terraform_result(
                session_id=session_id,
                result=sample_terraform_result,
                terraform_files=sample_terraform_files,
                target_repository="owner/repo",
                user_id=user_id,
            )

        assert session is not None
        assert session.terraform_result == sample_terraform_result
        assert session.terraform_files == sample_terraform_files
        assert session.target_repository == "owner/repo"
        assert session.plan_approved is False

        # Verify SQL was called with correct parameters
        mock_conn.fetchrow.assert_called_once()
        call_args = mock_conn.fetchrow.call_args
        assert call_args[0][1] == sample_terraform_result  # $1
        assert call_args[0][2] == sample_terraform_files  # $2
        assert call_args[0][3] == "owner/repo"  # $3
        assert call_args[0][4] == session_id  # $4
        assert call_args[0][5] == user_id  # $5

    @pytest.mark.asyncio
    async def test_returns_none_when_not_found(self, chat_service, sample_terraform_result, sample_terraform_files):
        """set_terraform_result should return None when session not found."""
        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = None

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=False)

            session = await chat_service.set_terraform_result(
                session_id=uuid4(),
                result=sample_terraform_result,
                terraform_files=sample_terraform_files,
                target_repository="owner/repo",
                user_id=uuid4(),
            )

        assert session is None

    @pytest.mark.asyncio
    async def test_resets_plan_approved(self, chat_service, sample_terraform_result, sample_terraform_files):
        """Storing new terraform result should reset plan_approved to False."""
        session_id = uuid4()
        user_id = uuid4()
        now = datetime.now(UTC)

        expected_row = {
            "id": session_id,
            "user_id": user_id,
            "repository_id": None,
            "title": "Test",
            "created_at": now,
            "updated_at": now,
            "selected_repository_ids": None,
            "active_deployment_id": None,
            "agent_mode": "PLAN",
            "current_intent": None,
            "target_repository": "owner/repo",
            "plan_approved": False,
            "plan_approved_at": None,
            "terraform_result": sample_terraform_result,
            "terraform_files": sample_terraform_files,
        }

        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = expected_row

        with patch("src.services.chat_service.get_db") as mock_get_db:
            mock_get_db.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get_db.return_value.__aexit__ = AsyncMock(return_value=False)

            await chat_service.set_terraform_result(
                session_id=session_id,
                result=sample_terraform_result,
                terraform_files=sample_terraform_files,
                target_repository="owner/repo",
                user_id=user_id,
            )

        # Verify SQL contains plan_approved = FALSE
        call_sql = mock_conn.fetchrow.call_args[0][0]
        assert "plan_approved = FALSE" in call_sql
        assert "plan_approved_at = NULL" in call_sql
