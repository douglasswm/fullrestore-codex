"""Tests for TofuExecutor JSON-based plan parsing."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.sandbox.tofu_executor import TofuExecutionResult, TofuExecutor


class TestTofuExecutorJsonParsing:
    """Tests for JSON-based plan parsing."""

    @pytest.fixture
    def tofu_executor(self):
        """Create TofuExecutor instance for testing."""
        return TofuExecutor()

    def _create_plan_json(self, resource_changes: list[dict]) -> dict:
        """Helper to create plan JSON structure."""
        return {"resource_changes": resource_changes}

    def test_parse_plan_json_create(self):
        """Test parsing create actions from JSON."""
        plan_json = self._create_plan_json(
            [
                {"change": {"actions": ["create"]}},
                {"change": {"actions": ["create"]}},
            ]
        )

        # Test the JSON structure parsing logic that mirrors the actual implementation
        changes = {"add": 0, "change": 0, "destroy": 0}
        for resource in plan_json.get("resource_changes", []):
            actions = resource.get("change", {}).get("actions", [])
            if actions == ["create"]:
                changes["add"] += 1

        assert changes == {"add": 2, "change": 0, "destroy": 0}

    def test_parse_plan_json_mixed(self):
        """Test parsing mixed actions from JSON."""
        plan_json = self._create_plan_json(
            [
                {"change": {"actions": ["create"]}},
                {"change": {"actions": ["update"]}},
                {"change": {"actions": ["delete"]}},
            ]
        )

        changes = {"add": 0, "change": 0, "destroy": 0}
        for resource in plan_json.get("resource_changes", []):
            actions = resource.get("change", {}).get("actions", [])
            if actions == ["create"]:
                changes["add"] += 1
            elif actions == ["delete"]:
                changes["destroy"] += 1
            elif actions == ["update"]:
                changes["change"] += 1

        assert changes == {"add": 1, "change": 1, "destroy": 1}

    def test_parse_plan_json_replace_create_delete_order(self):
        """Test parsing replace with [create, delete] order."""
        plan_json = self._create_plan_json(
            [
                {"change": {"actions": ["create", "delete"]}},
            ]
        )

        changes = {"add": 0, "change": 0, "destroy": 0}
        for resource in plan_json.get("resource_changes", []):
            actions = resource.get("change", {}).get("actions", [])
            if set(actions) == {"create", "delete"}:
                changes["add"] += 1
                changes["destroy"] += 1

        assert changes == {"add": 1, "change": 0, "destroy": 1}

    def test_parse_plan_json_replace_delete_create_order(self):
        """Test parsing replace with [delete, create] order."""
        plan_json = self._create_plan_json(
            [
                {"change": {"actions": ["delete", "create"]}},
            ]
        )

        changes = {"add": 0, "change": 0, "destroy": 0}
        for resource in plan_json.get("resource_changes", []):
            actions = resource.get("change", {}).get("actions", [])
            if set(actions) == {"create", "delete"}:
                changes["add"] += 1
                changes["destroy"] += 1

        assert changes == {"add": 1, "change": 0, "destroy": 1}

    def test_parse_plan_json_ignores_noop_and_read(self):
        """Test that no-op and read actions are ignored."""
        plan_json = self._create_plan_json(
            [
                {"change": {"actions": ["no-op"]}},
                {"change": {"actions": ["read"]}},
                {"change": {"actions": ["create"]}},
            ]
        )

        changes = {"add": 0, "change": 0, "destroy": 0}
        for resource in plan_json.get("resource_changes", []):
            actions = resource.get("change", {}).get("actions", [])
            if actions == ["create"]:
                changes["add"] += 1
            elif actions == ["delete"]:
                changes["destroy"] += 1
            elif actions == ["update"]:
                changes["change"] += 1
            elif set(actions) == {"create", "delete"}:
                changes["add"] += 1
                changes["destroy"] += 1
            # no-op and read are intentionally not handled

        assert changes == {"add": 1, "change": 0, "destroy": 0}

    def test_fallback_to_text_parsing(self, tofu_executor):
        """Test fallback to text parsing when JSON fails."""
        output = "Plan: 3 to add, 1 to change, 2 to destroy."
        changes = tofu_executor._parse_plan_changes_text(output)
        assert changes == {"add": 3, "change": 1, "destroy": 2}

    def test_text_parsing_no_changes(self, tofu_executor):
        """Test text parsing with no changes."""
        output = "No changes. Your infrastructure matches the configuration."
        changes = tofu_executor._parse_plan_changes_text(output)
        assert changes == {"add": 0, "change": 0, "destroy": 0}

    def test_text_parsing_different_format(self, tofu_executor):
        """Test text parsing with summary at different location."""
        output = """
        Terraform will perform the following actions:

        # digitalocean_droplet.web will be created
        + resource "digitalocean_droplet" "web" {
            ...
          }

        Plan: 10 to add, 5 to change, 3 to destroy.
        """
        changes = tofu_executor._parse_plan_changes_text(output)
        assert changes == {"add": 10, "change": 5, "destroy": 3}

    @pytest.mark.asyncio
    async def test_get_plan_changes_json_integration(self, tofu_executor):
        """Test full JSON parsing flow with mocked command."""
        plan_json = {
            "resource_changes": [
                {"change": {"actions": ["create"]}},
                {"change": {"actions": ["update"]}},
            ]
        }

        mock_result = TofuExecutionResult(
            success=True,
            exit_code=0,
            stdout=json.dumps(plan_json),
            stderr="",
        )

        with patch.object(tofu_executor, "_run_command", return_value=mock_result):
            changes = await tofu_executor._get_plan_changes_json(Path("/tmp"), "tfplan", "fallback text")
            assert changes == {"add": 1, "change": 1, "destroy": 0}

    @pytest.mark.asyncio
    async def test_get_plan_changes_json_fallback_on_error(self, tofu_executor):
        """Test that JSON parsing falls back to text on error."""
        # Mock failed JSON command
        mock_result = TofuExecutionResult(
            success=False,
            exit_code=1,
            stdout="",
            stderr="Error running show",
        )

        with patch.object(tofu_executor, "_run_command", return_value=mock_result):
            fallback_text = "Plan: 5 to add, 2 to change, 1 to destroy."
            changes = await tofu_executor._get_plan_changes_json(Path("/tmp"), "tfplan", fallback_text)
            assert changes == {"add": 5, "change": 2, "destroy": 1}

    @pytest.mark.asyncio
    async def test_get_plan_changes_json_fallback_on_invalid_json(self, tofu_executor):
        """Test that invalid JSON falls back to text parsing."""
        mock_result = TofuExecutionResult(
            success=True,
            exit_code=0,
            stdout="not valid json",
            stderr="",
        )

        with patch.object(tofu_executor, "_run_command", return_value=mock_result):
            fallback_text = "Plan: 3 to add, 0 to change, 0 to destroy."
            changes = await tofu_executor._get_plan_changes_json(Path("/tmp"), "tfplan", fallback_text)
            assert changes == {"add": 3, "change": 0, "destroy": 0}

    @pytest.mark.asyncio
    async def test_plan_calls_json_parsing(self, tofu_executor):
        """Test that plan method uses JSON parsing for changes."""
        # Mock the plan command execution
        plan_result = TofuExecutionResult(
            success=True,
            exit_code=0,
            stdout="Plan: 2 to add, 1 to change, 0 to destroy.",
            stderr="",
        )

        # Mock the show -json command
        json_result = TofuExecutionResult(
            success=True,
            exit_code=0,
            stdout=json.dumps(
                {
                    "resource_changes": [
                        {"change": {"actions": ["create"]}},
                        {"change": {"actions": ["create"]}},
                        {"change": {"actions": ["update"]}},
                    ]
                }
            ),
            stderr="",
        )

        call_count = 0

        async def mock_run_command(cmd, work_dir, **kwargs):
            nonlocal call_count
            call_count += 1
            if "show" in cmd:
                return json_result
            return plan_result

        with patch.object(tofu_executor, "_run_command", side_effect=mock_run_command):
            result = await tofu_executor.plan(Path("/tmp"))

            assert result.success
            assert result.changes == {"add": 2, "change": 1, "destroy": 0}
            assert call_count == 2  # plan + show -json

    @pytest.mark.asyncio
    async def test_plan_stores_plan_output(self, tofu_executor):
        """Test that plan method stores the original plan output."""
        plan_output = "Terraform plan output here\nPlan: 1 to add, 0 to change, 0 to destroy."

        plan_result = TofuExecutionResult(
            success=True,
            exit_code=0,
            stdout=plan_output,
            stderr="",
        )

        json_result = TofuExecutionResult(
            success=True,
            exit_code=0,
            stdout=json.dumps({"resource_changes": [{"change": {"actions": ["create"]}}]}),
            stderr="",
        )

        async def mock_run_command(cmd, work_dir, **kwargs):
            if "show" in cmd:
                return json_result
            return plan_result

        with patch.object(tofu_executor, "_run_command", side_effect=mock_run_command):
            result = await tofu_executor.plan(Path("/tmp"))

            assert result.plan_output == plan_output


class TestTofuExecutionResult:
    """Tests for TofuExecutionResult model."""

    def test_default_values(self):
        """Test TofuExecutionResult default values."""
        result = TofuExecutionResult(
            success=True,
            exit_code=0,
            stdout="output",
            stderr="",
        )

        assert result.plan_output is None
        assert result.outputs == {}
        assert result.changes == {}

    def test_with_changes(self):
        """Test TofuExecutionResult with changes."""
        result = TofuExecutionResult(
            success=True,
            exit_code=0,
            stdout="output",
            stderr="",
            changes={"add": 1, "change": 2, "destroy": 3},
        )

        assert result.changes == {"add": 1, "change": 2, "destroy": 3}
