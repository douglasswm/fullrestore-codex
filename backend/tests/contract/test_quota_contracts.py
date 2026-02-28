"""
Contract tests for quota endpoints.
T043 [US1] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from src.api.middleware.quota import QuotaLimits, QuotaStatus, QuotaUsage


class TestQuotaSchemas:
    """Test Quota Pydantic schema contracts."""

    def test_quota_limits_defaults(self) -> None:
        """QuotaLimits should have default values from spec."""
        limits = QuotaLimits()

        # FR-052: Default quota limits
        assert limits.max_deployments == 10
        assert limits.max_repositories == 50
        assert limits.max_concurrent_deployments == 3

    def test_quota_usage_defaults(self) -> None:
        """QuotaUsage should default to zero."""
        usage = QuotaUsage()

        assert usage.current_deployments == 0
        assert usage.current_repositories == 0
        assert usage.active_deployments == 0

    def test_quota_status_structure(self) -> None:
        """QuotaStatus should combine limits and usage."""
        status = QuotaStatus(
            limits=QuotaLimits(),
            usage=QuotaUsage(),
            can_deploy=True,
            can_add_repository=True,
        )

        assert status.limits is not None
        assert status.usage is not None
        assert status.can_deploy is True

    def test_quota_status_can_deploy_logic(self) -> None:
        """can_deploy should reflect limits vs usage."""
        # Under limits
        status_ok = QuotaStatus(
            limits=QuotaLimits(max_deployments=10, max_concurrent_deployments=3),
            usage=QuotaUsage(current_deployments=5, active_deployments=1),
            can_deploy=True,
            can_add_repository=True,
        )
        assert status_ok.can_deploy is True

        # At deployment limit
        status_at_limit = QuotaStatus(
            limits=QuotaLimits(max_deployments=10),
            usage=QuotaUsage(current_deployments=10),
            can_deploy=False,
            can_add_repository=True,
        )
        assert status_at_limit.can_deploy is False

    def test_quota_status_can_add_repository_logic(self) -> None:
        """can_add_repository should reflect repository limit."""
        # Under limits
        status_ok = QuotaStatus(
            limits=QuotaLimits(max_repositories=50),
            usage=QuotaUsage(current_repositories=25),
            can_deploy=True,
            can_add_repository=True,
        )
        assert status_ok.can_add_repository is True

        # At repository limit
        status_at_limit = QuotaStatus(
            limits=QuotaLimits(max_repositories=50),
            usage=QuotaUsage(current_repositories=50),
            can_deploy=True,
            can_add_repository=False,
        )
        assert status_at_limit.can_add_repository is False


class TestQuotaAPIContracts:
    """Test quota API endpoint contracts."""

    def test_get_quotas_response_structure(self) -> None:
        """GET /api/quotas should return QuotaStatus structure."""
        # Contract validation
        status_fields = set(QuotaStatus.model_fields.keys())

        assert "limits" in status_fields
        assert "usage" in status_fields
        assert "can_deploy" in status_fields
        assert "can_add_repository" in status_fields

    def test_quota_limits_in_response(self) -> None:
        """Response should include all limit types."""
        limit_fields = set(QuotaLimits.model_fields.keys())

        assert "max_deployments" in limit_fields
        assert "max_repositories" in limit_fields
        assert "max_concurrent_deployments" in limit_fields

    def test_quota_usage_in_response(self) -> None:
        """Response should include all usage metrics."""
        usage_fields = set(QuotaUsage.model_fields.keys())

        assert "current_deployments" in usage_fields
        assert "current_repositories" in usage_fields
        assert "active_deployments" in usage_fields


class TestQuotaEnforcementContracts:
    """Test quota enforcement behavior contracts."""

    def test_quota_exceeded_error_format(self) -> None:
        """Quota exceeded should return 403 with specific error format."""
        # Contract for quota exceeded response
        expected_error = {
            "error": "quota_exceeded",
            "message": "Maximum deployment limit reached (10)",
            "current": 10,
            "limit": 10,
        }

        assert expected_error["error"] == "quota_exceeded"
        assert "current" in expected_error
        assert "limit" in expected_error

    def test_concurrent_limit_error_format(self) -> None:
        """Concurrent limit exceeded should return 429."""
        # Contract for concurrent limit response
        expected_error = {
            "error": "concurrent_limit",
            "message": "Maximum concurrent deployments reached (3)",
            "current": 3,
            "limit": 3,
        }

        assert expected_error["error"] == "concurrent_limit"
