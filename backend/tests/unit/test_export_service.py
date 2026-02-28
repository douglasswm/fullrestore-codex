"""
Unit tests for export service.
T124 [US3] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest


class TestStateExport:
    """Tests for infrastructure state export functionality."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        return db

    @pytest.fixture
    def sample_infrastructure_states(self):
        """Sample infrastructure states for export."""
        return [
            {
                "id": str(uuid4()),
                "deployment_id": "deploy-1",
                "provider": "digitalocean",
                "resource_type": "app",
                "resource_id": "app-12345",
                "state_data": {
                    "name": "frontend-app",
                    "region": "nyc3",
                    "status": "running",
                },
                "created_at": datetime.now(UTC).isoformat(),
            },
            {
                "id": str(uuid4()),
                "deployment_id": "deploy-2",
                "provider": "cloudflare",
                "resource_type": "pages",
                "resource_id": "pages-67890",
                "state_data": {
                    "name": "docs-site",
                    "subdomain": "docs",
                    "status": "active",
                },
                "created_at": datetime.now(UTC).isoformat(),
            },
        ]

    @pytest.mark.asyncio
    async def test_export_to_json(self, mock_db, sample_infrastructure_states):
        """Should export infrastructure state to JSON format."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = sample_infrastructure_states

            result = await service.export_state(
                user_id="user-123",
                format="json",
            )

            assert result.format == "json"
            assert result.content_type == "application/json"
            assert isinstance(result.data, (str, bytes))

    @pytest.mark.asyncio
    async def test_export_to_yaml(self, mock_db, sample_infrastructure_states):
        """Should export infrastructure state to YAML format."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = sample_infrastructure_states

            result = await service.export_state(
                user_id="user-123",
                format="yaml",
            )

            assert result.format == "yaml"
            assert result.content_type in [
                "application/x-yaml",
                "text/yaml",
            ]

    @pytest.mark.asyncio
    async def test_export_to_csv(self, mock_db, sample_infrastructure_states):
        """Should export infrastructure state to CSV format."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = sample_infrastructure_states

            result = await service.export_state(
                user_id="user-123",
                format="csv",
            )

            assert result.format == "csv"
            assert result.content_type == "text/csv"

    @pytest.mark.asyncio
    async def test_export_to_terraform(self, mock_db, sample_infrastructure_states):
        """Should export to Terraform import format."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = sample_infrastructure_states

            result = await service.export_state(
                user_id="user-123",
                format="terraform",
            )

            assert result.format == "terraform"
            # Should contain terraform import commands
            assert "import" in result.data.lower() or "terraform" in result.data.lower()

    @pytest.mark.asyncio
    async def test_export_filtered_by_provider(self, mock_db, sample_infrastructure_states):
        """Should export only states from specified provider."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        do_states = [s for s in sample_infrastructure_states if s["provider"] == "digitalocean"]

        with patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = do_states

            await service.export_state(
                user_id="user-123",
                format="json",
                provider="digitalocean",
            )

            # Verify filter was applied
            mock_get.assert_called_once()
            call_kwargs = mock_get.call_args[1]
            assert call_kwargs.get("provider") == "digitalocean"

    @pytest.mark.asyncio
    async def test_export_filtered_by_deployment(self, mock_db):
        """Should export only states for specified deployment."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with patch.object(service, "_get_deployment_state", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = {"deployment_id": "deploy-1", "provider": "do"}

            await service.export_state(
                user_id="user-123",
                format="json",
                deployment_id="deploy-1",
            )

            mock_get.assert_called_once_with("user-123", "deploy-1")

    @pytest.mark.asyncio
    async def test_export_invalid_format_raises_error(self, mock_db):
        """Should raise error for unsupported export format."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with pytest.raises(ValueError, match="format|unsupported"):
            await service.export_state(
                user_id="user-123",
                format="invalid_format",
            )


class TestExportStorage:
    """Tests for storing exports in S3."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        db.commit = AsyncMock()
        db.add = MagicMock()
        return db

    @pytest.mark.asyncio
    async def test_store_export_to_s3(self, mock_db):
        """Should store export file to S3."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with (
            patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_get,
            patch("src.services.export_service.s3_client") as mock_s3,
        ):
            mock_get.return_value = [{"id": "1", "provider": "do"}]
            mock_s3.upload_file = AsyncMock(return_value="s3://exports/user-123/export-123.json")

            result = await service.export_state(
                user_id="user-123",
                format="json",
                store=True,
            )

            assert result.s3_url is not None
            mock_s3.upload_file.assert_called_once()

    @pytest.mark.asyncio
    async def test_export_generates_presigned_url(self, mock_db):
        """Should generate presigned download URL for stored export."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with (
            patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_get,
            patch("src.services.export_service.s3_client") as mock_s3,
        ):
            mock_get.return_value = [{"id": "1"}]
            mock_s3.upload_file = AsyncMock(return_value="s3://bucket/key")
            mock_s3.generate_presigned_url = MagicMock(return_value="https://s3.amazonaws.com/...")

            result = await service.export_state(
                user_id="user-123",
                format="json",
                store=True,
                generate_url=True,
            )

            assert result.download_url is not None
            mock_s3.generate_presigned_url.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_previous_exports(self, mock_db):
        """Should list previous exports for a user."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [
            MagicMock(
                id=uuid4(),
                format="json",
                created_at=datetime.now(UTC),
                s3_key="exports/user-123/export-1.json",
            ),
            MagicMock(
                id=uuid4(),
                format="yaml",
                created_at=datetime.now(UTC),
                s3_key="exports/user-123/export-2.yaml",
            ),
        ]
        mock_db.execute.return_value = mock_result

        exports = await service.list_exports("user-123")

        assert len(exports) == 2

    @pytest.mark.asyncio
    async def test_download_previous_export(self, mock_db):
        """Should download a previously stored export."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)
        export_id = uuid4()

        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = MagicMock(
            id=export_id,
            s3_key="exports/user-123/export-1.json",
            format="json",
        )
        mock_db.execute.return_value = mock_result

        with patch("src.services.export_service.s3_client") as mock_s3:
            mock_s3.download_file = AsyncMock(return_value=b'{"data": []}')

            result = await service.download_export("user-123", str(export_id))

            assert result is not None
            mock_s3.download_file.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_export(self, mock_db):
        """Should delete an export from S3 and database."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)
        export_id = uuid4()

        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = MagicMock(
            id=export_id,
            s3_key="exports/user-123/export-1.json",
        )
        mock_db.execute.return_value = mock_result

        with patch("src.services.export_service.s3_client") as mock_s3:
            mock_s3.delete_file = AsyncMock()

            await service.delete_export("user-123", str(export_id))

            mock_s3.delete_file.assert_called_once()
            mock_db.commit.assert_called()


class TestComplianceExport:
    """Tests for compliance-focused exports."""

    @pytest.fixture
    def mock_db(self):
        """Create mock database session."""
        db = MagicMock()
        db.execute = AsyncMock()
        return db

    @pytest.mark.asyncio
    async def test_export_with_audit_trail(self, mock_db):
        """Should include audit trail in compliance export."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with (
            patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_states,
            patch.object(service, "_get_audit_logs", new_callable=AsyncMock) as mock_audit,
        ):
            mock_states.return_value = [{"id": "1"}]
            mock_audit.return_value = [{"action": "created", "timestamp": "2024-01-01T00:00:00Z"}]

            result = await service.export_compliance_report(
                user_id="user-123",
                include_audit_trail=True,
            )

            assert "audit_trail" in result.data or mock_audit.called

    @pytest.mark.asyncio
    async def test_export_with_sbom_references(self, mock_db):
        """Should include SBOM references in compliance export."""
        from src.services.export_service import ExportService

        service = ExportService(mock_db)

        with (
            patch.object(service, "_get_user_states", new_callable=AsyncMock) as mock_states,
            patch.object(service, "_get_sbom_references", new_callable=AsyncMock) as mock_sbom,
        ):
            mock_states.return_value = [{"id": "1", "deployment_id": "deploy-1"}]
            mock_sbom.return_value = [{"deployment_id": "deploy-1", "sbom_url": "s3://sboms/..."}]

            await service.export_compliance_report(
                user_id="user-123",
                include_sbom_refs=True,
            )

            mock_sbom.assert_called_once()
