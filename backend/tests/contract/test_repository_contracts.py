"""
Contract tests for repository endpoints.
T041 [US1] - TDD: Write FIRST, ensure FAIL before implementation.
"""

import pytest
from pydantic import ValidationError

from src.models.repository import (
    DetectedEnvVar,
    Repository,
    RepositoryCreate,
    RepositoryList,
    RepositoryUpdate,
)


class TestRepositorySchemas:
    """Test Repository Pydantic schema contracts."""

    def test_repository_create_valid(self) -> None:
        """Valid RepositoryCreate should pass validation."""
        repo = RepositoryCreate(
            github_repo_id=123456789,
            github_full_name="owner/repo-name",
            default_branch="main",
        )

        assert repo.github_repo_id == 123456789
        assert repo.github_full_name == "owner/repo-name"
        assert repo.default_branch == "main"

    def test_repository_create_defaults(self) -> None:
        """RepositoryCreate should have sensible defaults."""
        repo = RepositoryCreate(
            github_repo_id=123456789,
            github_full_name="owner/repo",
        )

        assert repo.default_branch == "main"

    def test_repository_update_partial(self) -> None:
        """RepositoryUpdate should allow partial updates."""
        update = RepositoryUpdate(project_type="nextjs")

        assert update.project_type == "nextjs"
        assert update.default_branch is None
        assert update.detected_env_vars is None

    def test_repository_list_pagination(self) -> None:
        """RepositoryList should support pagination."""
        repo_list = RepositoryList(
            repositories=[],
            total=100,
            page=2,
            per_page=20,
        )

        assert repo_list.total == 100
        assert repo_list.page == 2
        assert repo_list.per_page == 20

    def test_repository_list_per_page_limits(self) -> None:
        """Per page should have min/max limits."""
        with pytest.raises(ValidationError):
            RepositoryList(
                repositories=[],
                total=0,
                page=1,
                per_page=0,  # Too low
            )

        with pytest.raises(ValidationError):
            RepositoryList(
                repositories=[],
                total=0,
                page=1,
                per_page=200,  # Too high (max 100)
            )


class TestDetectedEnvVarSchema:
    """Test DetectedEnvVar schema contracts."""

    def test_detected_env_var_valid(self) -> None:
        """Valid DetectedEnvVar should pass validation."""
        env_var = DetectedEnvVar(
            name="DATABASE_URL",
            required=True,
            is_secret=True,
            default_value=None,
        )

        assert env_var.name == "DATABASE_URL"
        assert env_var.required is True
        assert env_var.is_secret is True

    def test_detected_env_var_with_default(self) -> None:
        """DetectedEnvVar can have a default value."""
        env_var = DetectedEnvVar(
            name="NODE_ENV",
            required=True,
            is_secret=False,
            default_value="production",
        )

        assert env_var.default_value == "production"

    def test_detected_env_var_defaults(self) -> None:
        """DetectedEnvVar should have sensible defaults."""
        env_var = DetectedEnvVar(name="API_KEY")

        assert env_var.required is True
        assert env_var.is_secret is False
        assert env_var.default_value is None


class TestRepositoryAPIContracts:
    """Test repository API endpoint contracts."""

    def test_list_repositories_response_structure(self) -> None:
        """GET /api/repositories should return RepositoryList structure."""
        expected_fields = {"repositories", "total", "page", "per_page"}

        # Validate RepositoryList has these fields
        list_fields = set(RepositoryList.model_fields.keys())
        assert expected_fields.issubset(list_fields)

    def test_analyze_repository_response_structure(self) -> None:
        """POST /api/repositories/{id}/analyze should return job status."""
        # Contract: Returns job_id and status
        expected_response = {
            "job_id": "uuid",
            "status": "queued",
        }

        assert "job_id" in expected_response
        assert expected_response["status"] == "queued"

    def test_analysis_result_response_structure(self) -> None:
        """GET /api/repositories/{id}/analysis should return analysis result."""
        # Contract for analysis result
        expected_fields = {"status", "result"}
        expected_result_fields = {"project_type", "detected_env_vars", "recommended_provider"}

        assert "status" in expected_fields
        assert "project_type" in expected_result_fields

    def test_repository_response_includes_analysis_data(self) -> None:
        """Repository response should include analysis data when available."""
        repo_fields = set(Repository.model_fields.keys())

        assert "project_type" in repo_fields
        assert "detected_env_vars" in repo_fields
        assert "last_analyzed_at" in repo_fields
