"""
Integration tests for the full security pipeline.
T184 [US - Security Pipeline]
"""

from unittest.mock import AsyncMock, patch

import pytest


class TestSecurityPipelineIntegration:
    """Integration tests for the security pipeline."""

    @pytest.fixture
    def sample_terraform_files(self):
        """Create sample Terraform files for testing."""
        return {
            "main.tf": """
                resource "digitalocean_app" "app" {
                    spec {
                        name   = "my-app"
                        region = "nyc"
                    }
                }
            """,
            "variables.tf": """
                variable "app_name" {
                    type    = string
                    default = "my-app"
                }
            """,
            "outputs.tf": """
                output "live_url" {
                    value = digitalocean_app.app.live_url
                }
            """,
        }

    @pytest.fixture
    def sample_deployment_intent(self):
        """Create sample deployment intent for testing."""
        return {
            "version": "1.0.0",
            "project_type": "nextjs",
            "cloud_provider": "digitalocean",
            "region": "nyc1",
            "scaling_tier": "starter",
            "resources": {
                "cpu": "1 vCPU",
                "memory": "512 MB",
                "storage": "10 GB",
            },
        }

    @pytest.mark.asyncio
    async def test_security_pipeline_exists(self):
        """Verify SecurityPipeline class exists."""
        from src.services.security_pipeline import SecurityPipeline

        pipeline = SecurityPipeline()
        assert pipeline is not None

    @pytest.mark.asyncio
    async def test_run_iac_only_returns_result(self, sample_terraform_files, sample_deployment_intent):
        """run_iac_only should return SecurityPipelineResult."""
        from src.services.security_pipeline import SecurityPipeline, SecurityPipelineResult

        pipeline = SecurityPipeline()

        # Mock the underlying scanners
        with patch.object(pipeline.checkov, "scan") as mock_checkov, patch.object(pipeline.opa, "evaluate") as mock_opa:
            from src.security.base import SecurityResult

            mock_checkov.return_value = SecurityResult(
                passed=True,
                message="All checks passed",
                should_block=False,
            )
            mock_opa.return_value = SecurityResult(
                passed=True,
                message="Policy passed",
                should_block=False,
            )

            result = await pipeline.run_iac_only(
                terraform_files=sample_terraform_files,
                deployment_intent=sample_deployment_intent,
            )

            assert isinstance(result, SecurityPipelineResult)
            assert result.passed is True

    @pytest.mark.asyncio
    async def test_pipeline_blocks_on_checkov_failure(self, sample_terraform_files, sample_deployment_intent):
        """Pipeline should block deployment on checkov failure."""
        from src.services.security_pipeline import SecurityPipeline

        pipeline = SecurityPipeline()

        with patch.object(pipeline.checkov, "scan") as mock_checkov, patch.object(pipeline.opa, "evaluate") as mock_opa:
            from src.security.base import SecurityResult

            mock_checkov.return_value = SecurityResult(
                passed=False,
                message="2 IaC violations found",
                should_block=True,
                failed_checks=[
                    {"check_id": "CKV_AWS_1", "check_name": "Missing encryption"},
                    {"check_id": "CKV_AWS_2", "check_name": "Missing versioning"},
                ],
            )
            mock_opa.return_value = SecurityResult(
                passed=True,
                message="Policy passed",
            )

            result = await pipeline.run_iac_only(
                terraform_files=sample_terraform_files,
                deployment_intent=sample_deployment_intent,
            )

            assert result.passed is False
            assert "checkov" in result.blocking_failures

    @pytest.mark.asyncio
    async def test_pipeline_blocks_on_opa_failure(self, sample_terraform_files, sample_deployment_intent):
        """Pipeline should block deployment on OPA policy violation."""
        from src.services.security_pipeline import SecurityPipeline

        pipeline = SecurityPipeline()

        with patch.object(pipeline.checkov, "scan") as mock_checkov, patch.object(pipeline.opa, "evaluate") as mock_opa:
            from src.security.base import SecurityResult

            mock_checkov.return_value = SecurityResult(
                passed=True,
                message="All checks passed",
            )
            mock_opa.return_value = SecurityResult(
                passed=False,
                message="Policy violations found",
                should_block=True,
                violations=[
                    {"message": "Region not allowed"},
                ],
            )

            result = await pipeline.run_iac_only(
                terraform_files=sample_terraform_files,
                deployment_intent=sample_deployment_intent,
            )

            assert result.passed is False
            assert "opa" in result.blocking_failures

    @pytest.mark.asyncio
    async def test_full_scan_with_repo_path(self, tmp_path, sample_deployment_intent):
        """Full scan should run all scanners when repo_path provided."""
        from src.services.security_pipeline import SecurityPipeline

        # Create a simple repo structure
        (tmp_path / "package.json").write_text('{"name": "test"}')
        (tmp_path / "main.tf").write_text('resource "null_resource" "test" {}')

        pipeline = SecurityPipeline()

        with (
            patch.object(pipeline.gitleaks, "scan") as mock_gitleaks,
            patch.object(pipeline.trivy, "scan_fs") as mock_trivy,
            patch.object(pipeline.checkov, "scan") as mock_checkov,
            patch.object(pipeline.opa, "evaluate") as mock_opa,
            patch.object(pipeline.sbom, "generate") as mock_sbom,
        ):
            from src.security.base import SecurityResult
            from src.security.sbom import SBOMResult

            mock_gitleaks.return_value = SecurityResult(passed=True, message="No secrets")
            mock_trivy.return_value = SecurityResult(passed=True, message="No vulns")
            mock_checkov.return_value = SecurityResult(passed=True, message="Checks passed")
            mock_opa.return_value = SecurityResult(passed=True, message="Policy passed")
            mock_sbom.return_value = SBOMResult(
                success=True,
                sbom={"packages": []},
                message="SBOM generated",
            )

            result = await pipeline.run_full_scan(
                repo_path=str(tmp_path),
                terraform_files={"main.tf": 'resource "null_resource" "test" {}'},
                deployment_intent=sample_deployment_intent,
            )

            assert result.passed is True
            assert result.gitleaks_result is not None
            assert result.trivy_result is not None
            assert result.checkov_result is not None
            assert result.opa_result is not None
            assert result.sbom_result is not None

    @pytest.mark.asyncio
    async def test_sbom_failure_does_not_block(self, tmp_path, sample_deployment_intent):
        """SBOM generation failure should not block deployment."""
        from src.services.security_pipeline import SecurityPipeline

        (tmp_path / "main.tf").write_text('resource "null_resource" "test" {}')

        pipeline = SecurityPipeline()

        with (
            patch.object(pipeline.gitleaks, "scan") as mock_gitleaks,
            patch.object(pipeline.trivy, "scan_fs") as mock_trivy,
            patch.object(pipeline.checkov, "scan") as mock_checkov,
            patch.object(pipeline.opa, "evaluate") as mock_opa,
            patch.object(pipeline.sbom, "generate") as mock_sbom,
        ):
            from src.security.base import SecurityResult
            from src.security.sbom import SBOMResult

            mock_gitleaks.return_value = SecurityResult(passed=True, message="No secrets")
            mock_trivy.return_value = SecurityResult(passed=True, message="No vulns")
            mock_checkov.return_value = SecurityResult(passed=True, message="Checks passed")
            mock_opa.return_value = SecurityResult(passed=True, message="Policy passed")
            # SBOM fails but should_block is False
            mock_sbom.return_value = SBOMResult(
                success=False,
                message="Syft failed",
                error="syft not found",
                should_block=False,
            )

            result = await pipeline.run_full_scan(
                repo_path=str(tmp_path),
                terraform_files={"main.tf": 'resource "null_resource" "test" {}'},
                deployment_intent=sample_deployment_intent,
            )

            # Should still pass because SBOM is non-blocking
            assert result.passed is True
            assert result.sbom_result is not None
            assert result.sbom_result.success is False

    @pytest.mark.asyncio
    async def test_multiple_blockers_reported(self, sample_terraform_files, sample_deployment_intent):
        """Pipeline should report all blocking failures."""
        from src.services.security_pipeline import SecurityPipeline

        pipeline = SecurityPipeline()

        with patch.object(pipeline.checkov, "scan") as mock_checkov, patch.object(pipeline.opa, "evaluate") as mock_opa:
            from src.security.base import SecurityResult

            # Both checkov and OPA fail
            mock_checkov.return_value = SecurityResult(
                passed=False,
                message="IaC violations",
                should_block=True,
                failed_checks=[{"check_id": "TEST"}],
            )
            mock_opa.return_value = SecurityResult(
                passed=False,
                message="Policy violations",
                should_block=True,
                violations=[{"message": "Test violation"}],
            )

            result = await pipeline.run_iac_only(
                terraform_files=sample_terraform_files,
                deployment_intent=sample_deployment_intent,
            )

            assert result.passed is False
            assert "checkov" in result.blocking_failures
            assert "opa" in result.blocking_failures
            assert len(result.blocking_failures) == 2


class TestSecurityPipelineInExecution:
    """Tests for security pipeline integration in execution service."""

    @pytest.fixture
    def mock_services(self):
        """Create mock services for execution testing."""
        with (
            patch("src.services.execution_service.deployment_service") as mock_deploy,
            patch("src.services.execution_service.log_service") as mock_log,
            patch("src.services.execution_service.quota_service") as mock_quota,
            patch("src.services.execution_service.analysis_service") as mock_analysis,
            patch("src.services.execution_service.cognitive_service") as mock_cognitive,
        ):
            mock_deploy.save_deployment = AsyncMock()
            mock_deploy.update_deployment_status = AsyncMock()
            mock_log.log = AsyncMock()
            mock_log.broadcast_completion = AsyncMock()
            mock_log.broadcast_failure = AsyncMock()
            mock_quota.check_deployment_quota = AsyncMock()
            mock_quota.check_concurrent_quota = AsyncMock()
            mock_quota.increment_active_deployments = AsyncMock()
            mock_quota.decrement_active_deployments = AsyncMock()
            mock_quota.increment_deployment_count = AsyncMock()

            yield {
                "deployment": mock_deploy,
                "log": mock_log,
                "quota": mock_quota,
                "analysis": mock_analysis,
                "cognitive": mock_cognitive,
            }

    @pytest.mark.asyncio
    async def test_execution_service_has_security_pipeline(self):
        """Execution service should import security pipeline."""
        from src.services.execution_service import get_security_pipeline

        pipeline = get_security_pipeline()
        assert pipeline is not None
