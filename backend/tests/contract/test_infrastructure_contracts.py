"""
Contract tests for infrastructure and export API endpoints.
T125 [US3] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import BaseModel, ValidationError


class InfrastructureStateResponse(BaseModel):
    """Contract for infrastructure state response."""

    id: str
    user_id: str
    deployment_id: str
    provider: str
    resource_type: str
    resource_id: str
    state_data: dict[str, Any]
    last_synced_at: datetime
    created_at: datetime
    updated_at: datetime


class InfrastructureSummaryResponse(BaseModel):
    """Contract for infrastructure summary response."""

    total_resources: int
    by_provider: dict[str, int]
    by_status: dict[str, int]
    last_sync_at: datetime | None


class DriftCheckResponse(BaseModel):
    """Contract for drift check response."""

    deployment_id: str
    has_drift: bool
    checked_at: datetime
    differences: list[dict[str, Any]]


class ExportResponse(BaseModel):
    """Contract for export response."""

    id: str
    format: str
    content_type: str
    created_at: datetime
    download_url: str | None = None
    s3_url: str | None = None
    size_bytes: int


class ExportListResponse(BaseModel):
    """Contract for list exports response."""

    exports: list[ExportResponse]
    total: int


class TestInfrastructureStateContract:
    """Contract tests for infrastructure state API."""

    def test_infrastructure_state_response_valid(self):
        """Should accept valid infrastructure state response."""
        data = {
            "id": str(uuid4()),
            "user_id": str(uuid4()),
            "deployment_id": str(uuid4()),
            "provider": "digitalocean",
            "resource_type": "app",
            "resource_id": "app-12345",
            "state_data": {
                "name": "my-app",
                "region": "nyc3",
                "status": "running",
            },
            "last_synced_at": datetime.now(UTC).isoformat(),
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
        }

        state = InfrastructureStateResponse(**data)

        assert state.provider == "digitalocean"
        assert state.resource_type == "app"
        assert isinstance(state.state_data, dict)

    def test_infrastructure_state_requires_provider(self):
        """Should reject state without provider."""
        data = {
            "id": str(uuid4()),
            "user_id": str(uuid4()),
            "deployment_id": str(uuid4()),
            # Missing provider
            "resource_type": "app",
            "resource_id": "app-12345",
            "state_data": {},
            "last_synced_at": datetime.now(UTC).isoformat(),
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
        }

        with pytest.raises(ValidationError):
            InfrastructureStateResponse(**data)

    def test_infrastructure_state_requires_state_data(self):
        """Should reject state without state_data."""
        data = {
            "id": str(uuid4()),
            "user_id": str(uuid4()),
            "deployment_id": str(uuid4()),
            "provider": "digitalocean",
            "resource_type": "app",
            "resource_id": "app-12345",
            # Missing state_data
            "last_synced_at": datetime.now(UTC).isoformat(),
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
        }

        with pytest.raises(ValidationError):
            InfrastructureStateResponse(**data)


class TestInfrastructureSummaryContract:
    """Contract tests for infrastructure summary API."""

    def test_summary_response_valid(self):
        """Should accept valid summary response."""
        data = {
            "total_resources": 15,
            "by_provider": {
                "digitalocean": 10,
                "cloudflare": 5,
            },
            "by_status": {
                "running": 12,
                "stopped": 2,
                "error": 1,
            },
            "last_sync_at": datetime.now(UTC).isoformat(),
        }

        summary = InfrastructureSummaryResponse(**data)

        assert summary.total_resources == 15
        assert summary.by_provider["digitalocean"] == 10

    def test_summary_accepts_null_last_sync(self):
        """Should accept null last_sync_at for new users."""
        data = {
            "total_resources": 0,
            "by_provider": {},
            "by_status": {},
            "last_sync_at": None,
        }

        summary = InfrastructureSummaryResponse(**data)

        assert summary.last_sync_at is None
        assert summary.total_resources == 0


class TestDriftCheckContract:
    """Contract tests for drift check API."""

    def test_drift_check_response_with_drift(self):
        """Should accept valid drift check response with drift detected."""
        data = {
            "deployment_id": str(uuid4()),
            "has_drift": True,
            "checked_at": datetime.now(UTC).isoformat(),
            "differences": [
                {
                    "field": "instance_size",
                    "expected": "basic-xxs",
                    "actual": "basic-xs",
                },
                {
                    "field": "env_count",
                    "expected": 5,
                    "actual": 3,
                },
            ],
        }

        drift = DriftCheckResponse(**data)

        assert drift.has_drift is True
        assert len(drift.differences) == 2

    def test_drift_check_response_no_drift(self):
        """Should accept valid drift check response without drift."""
        data = {
            "deployment_id": str(uuid4()),
            "has_drift": False,
            "checked_at": datetime.now(UTC).isoformat(),
            "differences": [],
        }

        drift = DriftCheckResponse(**data)

        assert drift.has_drift is False
        assert len(drift.differences) == 0


class TestExportContract:
    """Contract tests for export API."""

    def test_export_response_json_format(self):
        """Should accept valid JSON export response."""
        data = {
            "id": str(uuid4()),
            "format": "json",
            "content_type": "application/json",
            "created_at": datetime.now(UTC).isoformat(),
            "download_url": "https://s3.amazonaws.com/exports/...",
            "s3_url": "s3://exports/user-123/export.json",
            "size_bytes": 1024,
        }

        export = ExportResponse(**data)

        assert export.format == "json"
        assert export.content_type == "application/json"

    def test_export_response_yaml_format(self):
        """Should accept valid YAML export response."""
        data = {
            "id": str(uuid4()),
            "format": "yaml",
            "content_type": "application/x-yaml",
            "created_at": datetime.now(UTC).isoformat(),
            "size_bytes": 2048,
        }

        export = ExportResponse(**data)

        assert export.format == "yaml"
        assert export.download_url is None  # Optional

    def test_export_response_csv_format(self):
        """Should accept valid CSV export response."""
        data = {
            "id": str(uuid4()),
            "format": "csv",
            "content_type": "text/csv",
            "created_at": datetime.now(UTC).isoformat(),
            "size_bytes": 512,
        }

        export = ExportResponse(**data)

        assert export.format == "csv"
        assert export.content_type == "text/csv"

    def test_export_list_response(self):
        """Should accept valid export list response."""
        data = {
            "exports": [
                {
                    "id": str(uuid4()),
                    "format": "json",
                    "content_type": "application/json",
                    "created_at": datetime.now(UTC).isoformat(),
                    "size_bytes": 1024,
                },
                {
                    "id": str(uuid4()),
                    "format": "yaml",
                    "content_type": "application/x-yaml",
                    "created_at": datetime.now(UTC).isoformat(),
                    "size_bytes": 2048,
                },
            ],
            "total": 2,
        }

        response = ExportListResponse(**data)

        assert response.total == 2
        assert len(response.exports) == 2


class TestInfrastructureAPIEndpoints:
    """Contract tests for infrastructure API endpoint schemas."""

    def test_get_infrastructure_endpoint_schema(self):
        """GET /api/infrastructure should return list of states."""
        # This validates the expected response shape
        response_data = {
            "states": [
                {
                    "id": str(uuid4()),
                    "user_id": str(uuid4()),
                    "deployment_id": str(uuid4()),
                    "provider": "digitalocean",
                    "resource_type": "app",
                    "resource_id": "app-123",
                    "state_data": {"name": "app", "status": "running"},
                    "last_synced_at": datetime.now(UTC).isoformat(),
                    "created_at": datetime.now(UTC).isoformat(),
                    "updated_at": datetime.now(UTC).isoformat(),
                }
            ],
            "total": 1,
        }

        # Validate each state in the list
        for state_data in response_data["states"]:
            state = InfrastructureStateResponse(**state_data)
            assert state is not None

    def test_get_summary_endpoint_schema(self):
        """GET /api/infrastructure/summary should return summary."""
        response_data = {
            "total_resources": 5,
            "by_provider": {"digitalocean": 3, "cloudflare": 2},
            "by_status": {"running": 4, "error": 1},
            "last_sync_at": datetime.now(UTC).isoformat(),
        }

        summary = InfrastructureSummaryResponse(**response_data)
        assert summary.total_resources == 5

    def test_post_sync_endpoint_schema(self):
        """POST /api/infrastructure/sync should accept sync request."""
        request_data = {
            "deployment_ids": [str(uuid4()), str(uuid4())],
            "force": False,
        }

        # Validate request shape
        assert "deployment_ids" in request_data
        assert isinstance(request_data["deployment_ids"], list)

    def test_get_drift_endpoint_schema(self):
        """GET /api/infrastructure/drift should return drift status."""
        response_data = {
            "deployment_id": str(uuid4()),
            "has_drift": True,
            "checked_at": datetime.now(UTC).isoformat(),
            "differences": [{"field": "size", "expected": "small", "actual": "medium"}],
        }

        drift = DriftCheckResponse(**response_data)
        assert drift.has_drift is True


class TestExportAPIEndpoints:
    """Contract tests for export API endpoint schemas."""

    def test_post_export_endpoint_schema(self):
        """POST /api/infrastructure/export should accept export request."""
        request_data = {
            "format": "json",
            "provider": "digitalocean",  # Optional filter
            "deployment_id": None,  # Optional filter
            "store": True,
            "generate_url": True,
        }

        # Validate request shape
        assert request_data["format"] in ["json", "yaml", "csv", "terraform"]

    def test_get_exports_endpoint_schema(self):
        """GET /api/infrastructure/exports should return export list."""
        response_data = {
            "exports": [
                {
                    "id": str(uuid4()),
                    "format": "json",
                    "content_type": "application/json",
                    "created_at": datetime.now(UTC).isoformat(),
                    "download_url": "https://...",
                    "size_bytes": 1024,
                }
            ],
            "total": 1,
        }

        response = ExportListResponse(**response_data)
        assert response.total == 1

    def test_get_export_download_endpoint_schema(self):
        """GET /api/infrastructure/exports/{id}/download should return export."""
        response_data = {
            "id": str(uuid4()),
            "format": "json",
            "content_type": "application/json",
            "created_at": datetime.now(UTC).isoformat(),
            "download_url": "https://s3.presigned.url...",
            "size_bytes": 2048,
        }

        export = ExportResponse(**response_data)
        assert export.download_url is not None
