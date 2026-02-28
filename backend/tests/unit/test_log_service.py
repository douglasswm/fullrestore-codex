"""
Unit tests for log_service.
T047 [US1] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from uuid import uuid4

import pytest

from src.models.deployment_log import LogType
from src.services.log_service import LogService


class TestLogService:
    """Test deployment log service."""

    @pytest.mark.asyncio
    async def test_log_message(self) -> None:
        """Log a message for a deployment."""
        service = LogService()
        deployment_id = str(uuid4())

        entry = await service.log(
            deployment_id=deployment_id,
            message="Deployment started...",
            log_type="stdout",
        )

        assert entry.deployment_id == deployment_id
        assert entry.message == "Deployment started..."
        assert entry.log_type == LogType.STDOUT

    @pytest.mark.asyncio
    async def test_log_stdout(self) -> None:
        """Log stdout line."""
        service = LogService()
        deployment_id = str(uuid4())

        entry = await service.log_stdout(deployment_id, "Output line")

        assert entry.log_type == LogType.STDOUT
        assert entry.message == "Output line"

    @pytest.mark.asyncio
    async def test_log_stderr(self) -> None:
        """Log stderr line."""
        service = LogService()
        deployment_id = str(uuid4())

        entry = await service.log_stderr(deployment_id, "Error line")

        assert entry.log_type == LogType.STDERR
        assert entry.message == "Error line"

    @pytest.mark.asyncio
    async def test_log_system(self) -> None:
        """Log system message with metadata."""
        service = LogService()
        deployment_id = str(uuid4())

        entry = await service.log_system(
            deployment_id,
            "Transitioning to PROVISIONING",
            metadata={"phase": "provisioning"},
        )

        assert entry.log_type == LogType.SYSTEM
        assert "metadata" in entry.model_dump()

    @pytest.mark.asyncio
    async def test_get_logs(self) -> None:
        """Get logs for a deployment."""
        service = LogService()
        deployment_id = str(uuid4())

        # Add some logs
        await service.log_stdout(deployment_id, "Line 1")
        await service.log_stdout(deployment_id, "Line 2")
        await service.log_stderr(deployment_id, "Error")

        logs = await service.get_logs(deployment_id)

        assert len(logs) == 3

    @pytest.mark.asyncio
    async def test_get_logs_filtered_by_type(self) -> None:
        """Get only stderr logs."""
        service = LogService()
        deployment_id = str(uuid4())

        # Add mixed logs
        await service.log_stdout(deployment_id, "Output")
        await service.log_stderr(deployment_id, "Error 1")
        await service.log_stderr(deployment_id, "Error 2")

        logs = await service.get_logs(deployment_id, log_type=LogType.STDERR)

        assert len(logs) == 2
        for log in logs:
            assert log.log_type == LogType.STDERR

    @pytest.mark.asyncio
    async def test_get_logs_with_pagination(self) -> None:
        """Get logs with offset and limit."""
        service = LogService()
        deployment_id = str(uuid4())

        # Add multiple logs
        for i in range(10):
            await service.log_stdout(deployment_id, f"Line {i}")

        # Get with pagination
        logs = await service.get_logs(deployment_id, limit=3, offset=5)

        assert len(logs) == 3
        assert logs[0].message == "Line 5"

    @pytest.mark.asyncio
    async def test_clear_logs(self) -> None:
        """Clear logs for a deployment."""
        service = LogService()
        deployment_id = str(uuid4())

        await service.log_stdout(deployment_id, "Line 1")
        await service.log_stdout(deployment_id, "Line 2")

        count = await service.clear_logs(deployment_id)

        assert count == 2
        logs = await service.get_logs(deployment_id)
        assert len(logs) == 0


class TestLogExport:
    """Test log export functionality."""

    @pytest.mark.asyncio
    async def test_export_logs_json(self) -> None:
        """Export logs as JSON."""
        service = LogService()
        deployment_id = str(uuid4())

        await service.log_stdout(deployment_id, "Test line")

        export = await service.export_logs(deployment_id, format="json")

        assert "Test line" in export
        assert "[" in export  # JSON array

    @pytest.mark.asyncio
    async def test_export_logs_text(self) -> None:
        """Export logs as plain text."""
        service = LogService()
        deployment_id = str(uuid4())

        await service.log_stdout(deployment_id, "Test line")

        export = await service.export_logs(deployment_id, format="text")

        assert "Test line" in export
        assert "[stdout]" in export


class TestBroadcasting:
    """Test log broadcasting methods."""

    @pytest.mark.asyncio
    async def test_broadcast_completion(self) -> None:
        """Broadcast deployment completion."""
        service = LogService()
        deployment_id = str(uuid4())

        # Should not raise even without Redis
        await service.broadcast_completion(
            deployment_id,
            live_url="https://example.com",
        )

    @pytest.mark.asyncio
    async def test_broadcast_failure(self) -> None:
        """Broadcast deployment failure."""
        service = LogService()
        deployment_id = str(uuid4())

        # Should not raise even without Redis
        await service.broadcast_failure(
            deployment_id,
            error="Deployment failed",
        )
