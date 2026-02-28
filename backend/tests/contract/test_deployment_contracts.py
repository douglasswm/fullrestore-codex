"""
Contract tests for deployment endpoints.
T042 [US1] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.models.deployment import (
    BatchDeploymentRequest,
    BatchDeploymentResponse,
    Deployment,
    DeploymentCreate,
    DeploymentHistory,
    DeploymentList,
    DeploymentStatus,
    DeploymentSummary,
)
from src.models.deployment_log import (
    DeploymentLogEntry,
    DeploymentLogsQuery,
    DeploymentLogsResponse,
    LogType,
)


class TestDeploymentSchemas:
    """Test Deployment Pydantic schema contracts."""

    def test_deployment_create_valid(self) -> None:
        """Valid DeploymentCreate should pass validation."""
        deployment = DeploymentCreate(
            repository_id=uuid4(),
            provider="digitalocean",
        )

        assert deployment.provider == "digitalocean"
        assert deployment.intent_id is None

    def test_deployment_create_with_overrides(self) -> None:
        """DeploymentCreate can include optional overrides."""
        deployment = DeploymentCreate(
            repository_id=uuid4(),
            provider="cloudflare",
            region="eu-west",
            tier="professional",
            environment_variables={"API_KEY": "secret123"},
        )

        assert deployment.region == "eu-west"
        assert deployment.tier == "professional"
        assert deployment.environment_variables["API_KEY"] == "secret123"

    def test_deployment_status_enum_values(self) -> None:
        """All deployment statuses should be defined."""
        expected_statuses = [
            "pending",
            "analyzing",
            "provisioning",
            "deploying",
            "live",
            "failed",
            "destroying",
            "destroyed",
            "rolling_back",
        ]

        for status in expected_statuses:
            assert hasattr(DeploymentStatus, status.upper())

    def test_deployment_summary_minimal_fields(self) -> None:
        """DeploymentSummary should have essential fields for list view."""
        fields = set(DeploymentSummary.model_fields.keys())

        essential_fields = {"id", "repository_id", "provider", "status", "live_url", "created_at"}
        assert essential_fields.issubset(fields)


class TestDeploymentListSchema:
    """Test deployment list pagination contracts."""

    def test_deployment_list_structure(self) -> None:
        """DeploymentList should have pagination fields."""
        fields = set(DeploymentList.model_fields.keys())

        assert "deployments" in fields
        assert "total" in fields
        assert "page" in fields
        assert "per_page" in fields

    def test_deployment_list_pagination_limits(self) -> None:
        """Pagination should have reasonable limits."""
        with pytest.raises(ValidationError):
            DeploymentList(
                deployments=[],
                total=0,
                page=0,  # Must be >= 1
                per_page=20,
            )


class TestBatchDeploymentSchemas:
    """Test batch deployment contracts."""

    def test_batch_deployment_request_valid(self) -> None:
        """Valid batch deployment request should pass validation."""
        request = BatchDeploymentRequest(
            deployments=[
                DeploymentCreate(repository_id=uuid4(), provider="digitalocean"),
                DeploymentCreate(repository_id=uuid4(), provider="cloudflare"),
            ]
        )

        assert len(request.deployments) == 2

    def test_batch_deployment_request_max_limit(self) -> None:
        """Batch deployment should have max limit of 10."""
        with pytest.raises(ValidationError):
            BatchDeploymentRequest(
                deployments=[
                    DeploymentCreate(repository_id=uuid4(), provider="digitalocean")
                    for _ in range(11)  # Too many
                ]
            )

    def test_batch_deployment_request_min_one(self) -> None:
        """Batch deployment needs at least one deployment."""
        with pytest.raises(ValidationError):
            BatchDeploymentRequest(deployments=[])

    def test_batch_deployment_response_structure(self) -> None:
        """Batch response should include success and failure info."""
        response = BatchDeploymentResponse(
            deployment_ids=[uuid4(), uuid4()],
            failed=[{"repository_id": str(uuid4()), "error": "Quota exceeded"}],
        )

        assert len(response.deployment_ids) == 2
        assert len(response.failed) == 1


class TestDeploymentHistorySchema:
    """Test deployment history contracts."""

    def test_deployment_history_structure(self) -> None:
        """DeploymentHistory should have version info."""
        fields = set(DeploymentHistory.model_fields.keys())

        assert "deployment_id" in fields
        assert "version" in fields
        assert "deployment_intent" in fields
        assert "expires_at" in fields


class TestDeploymentLogSchemas:
    """Test deployment log contracts."""

    def test_log_type_enum(self) -> None:
        """Log types should include stdout, stderr, system."""
        assert LogType.STDOUT.value == "stdout"
        assert LogType.STDERR.value == "stderr"
        assert LogType.SYSTEM.value == "system"

    def test_deployment_log_entry_structure(self) -> None:
        """Log entries should have required fields."""
        fields = set(DeploymentLogEntry.model_fields.keys())

        assert "id" in fields
        assert "deployment_id" in fields
        assert "log_type" in fields
        assert "line" in fields
        assert "timestamp" in fields

    def test_deployment_logs_query_defaults(self) -> None:
        """Log query should have sensible defaults."""
        query = DeploymentLogsQuery()

        assert query.log_type is None  # All types
        assert query.limit == 1000
        assert query.offset == 0

    def test_deployment_logs_query_limits(self) -> None:
        """Log query should have max limit."""
        with pytest.raises(ValidationError):
            DeploymentLogsQuery(limit=20000)  # Max is 10000

    def test_deployment_logs_response_structure(self) -> None:
        """Logs response should include pagination info."""
        response = DeploymentLogsResponse(
            logs=[],
            total_count=1000,
            has_more=True,
        )

        assert response.total_count == 1000
        assert response.has_more is True


class TestDeploymentPreviewSchemas:
    """Test deployment preview request contracts."""

    def test_preview_request_accepts_user_preferences(self) -> None:
        """DeploymentPreviewRequest should accept user_preferences field."""
        from src.api.deployments import DeploymentPreviewRequest

        request = DeploymentPreviewRequest(
            repository_url="owner/repo",
            branch="main",
            provider="digitalocean",
            scaling_tier="starter",
            user_preferences="Deploy to EU for GDPR compliance",
        )

        assert request.user_preferences == "Deploy to EU for GDPR compliance"

    def test_preview_request_user_preferences_optional(self) -> None:
        """user_preferences field should be optional."""
        from src.api.deployments import DeploymentPreviewRequest

        request = DeploymentPreviewRequest(
            repository_url="owner/repo",
        )

        assert request.user_preferences is None

    def test_preview_request_user_preferences_max_length(self) -> None:
        """user_preferences should enforce 500 character max length."""
        from src.api.deployments import DeploymentPreviewRequest

        with pytest.raises(ValidationError):
            DeploymentPreviewRequest(
                repository_url="owner/repo",
                user_preferences="x" * 501,  # Over 500 char limit
            )

    def test_preview_request_user_preferences_exactly_500(self) -> None:
        """user_preferences should accept exactly 500 characters."""
        from src.api.deployments import DeploymentPreviewRequest

        request = DeploymentPreviewRequest(
            repository_url="owner/repo",
            user_preferences="x" * 500,  # Exactly 500 chars
        )

        assert len(request.user_preferences) == 500


class TestDeploymentRequestSchemas:
    """Test deployment request contracts."""

    def test_deployment_request_accepts_user_preferences(self) -> None:
        """DeploymentRequest should accept user_preferences field."""
        from src.api.deployments import DeploymentRequest

        request = DeploymentRequest(
            repository_url="owner/repo",
            provider_credentials={"do_token": "test"},
            user_preferences="Enable auto-scaling for high traffic",
        )

        assert request.user_preferences == "Enable auto-scaling for high traffic"

    def test_deployment_request_user_preferences_optional(self) -> None:
        """user_preferences should be optional in deployment request."""
        from src.api.deployments import DeploymentRequest

        request = DeploymentRequest(
            repository_url="owner/repo",
            provider_credentials={"do_token": "test"},
        )

        assert request.user_preferences is None


class TestDeploymentAPIContracts:
    """Test deployment API endpoint contracts."""

    def test_create_intent_response_structure(self) -> None:
        """POST /api/deployments/intent should return intent with ID."""
        # Contract for intent generation response
        expected_fields = {"intent_id", "deployment_intent", "expires_at"}

        # Validate from DeploymentIntentResponse model
        from src.models.deployment_intent import DeploymentIntentResponse

        response_fields = set(DeploymentIntentResponse.model_fields.keys())

        assert expected_fields.issubset(response_fields)

    def test_deployment_response_includes_diagram(self) -> None:
        """Deployment response should include ASCII diagram from intent."""
        fields = set(Deployment.model_fields.keys())

        assert "deployment_intent" in fields  # Contains ascii_diagram

    def test_deployment_status_response_structure(self) -> None:
        """GET /api/deployments/{id} should return full deployment."""
        fields = set(Deployment.model_fields.keys())

        essential = {
            "id",
            "status",
            "live_url",
            "error_message",
            "deployment_intent",
            "created_at",
            "deployed_at",
        }
        assert essential.issubset(fields)
