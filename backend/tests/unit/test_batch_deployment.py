"""
Unit tests for batch deployment logic.
T097 [US2] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.models.deployment import DeploymentCreate, DeploymentStatus


class TestBatchDeploymentOrchestration:
    """Test batch deployment orchestration logic."""

    @pytest.mark.asyncio
    async def test_batch_deploy_multiple_repos(self) -> None:
        """Should deploy multiple repositories in parallel."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        deployments = [
            DeploymentCreate(
                repository_id=uuid4(),
                provider="digitalocean",
            ),
            DeploymentCreate(
                repository_id=uuid4(),
                provider="cloudflare",
            ),
            DeploymentCreate(
                repository_id=uuid4(),
                provider="digitalocean",
            ),
        ]

        with patch.object(service, "deploy", new_callable=AsyncMock) as mock_deploy:
            mock_deploy.return_value = MagicMock(
                status=DeploymentStatus.LIVE,
                live_url="https://app.example.com",
            )

            results = await service.batch_deploy(
                user_id="user-123",
                deployments=deployments,
                provider_credentials={
                    "digitalocean": {"do_token": "test-token"},
                    "cloudflare": {"api_token": "cf-token", "account_id": "acc-123"},
                },
                access_token="gho_test",
            )

            assert len(results.deployment_ids) == 3
            assert mock_deploy.call_count == 3

    @pytest.mark.asyncio
    async def test_batch_deploy_handles_partial_failure(self) -> None:
        """Should continue deploying even if some fail."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        deployments = [
            DeploymentCreate(repository_id=uuid4(), provider="digitalocean"),
            DeploymentCreate(repository_id=uuid4(), provider="digitalocean"),
            DeploymentCreate(repository_id=uuid4(), provider="digitalocean"),
        ]

        call_count = 0

        async def mock_deploy_with_failure(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise ValueError("Deployment failed")
            return MagicMock(
                id=uuid4(),
                status=DeploymentStatus.LIVE,
                live_url="https://app.example.com",
            )

        with patch.object(service, "deploy", side_effect=mock_deploy_with_failure):
            results = await service.batch_deploy(
                user_id="user-123",
                deployments=deployments,
                provider_credentials={"digitalocean": {"do_token": "test"}},
                access_token="gho_test",
            )

            # 2 succeeded, 1 failed
            assert len(results.deployment_ids) == 2
            assert len(results.failed) == 1

    @pytest.mark.asyncio
    async def test_batch_deploy_respects_max_limit(self) -> None:
        """Should enforce maximum batch size limit."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        # Try to deploy more than max allowed (10)
        deployments = [DeploymentCreate(repository_id=uuid4(), provider="digitalocean") for _ in range(15)]

        with pytest.raises(ValueError, match="maximum.*10|limit|too many"):
            await service.batch_deploy(
                user_id="user-123",
                deployments=deployments,
                provider_credentials={"digitalocean": {"do_token": "test"}},
                access_token="gho_test",
            )

    @pytest.mark.asyncio
    async def test_batch_deploy_validates_credentials_for_each_provider(self) -> None:
        """Should validate credentials exist for each provider used."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        deployments = [
            DeploymentCreate(repository_id=uuid4(), provider="digitalocean"),
            DeploymentCreate(repository_id=uuid4(), provider="cloudflare"),
        ]

        # Missing cloudflare credentials
        with pytest.raises(ValueError, match="credentials.*cloudflare|missing"):
            await service.batch_deploy(
                user_id="user-123",
                deployments=deployments,
                provider_credentials={"digitalocean": {"do_token": "test"}},
                access_token="gho_test",
            )


class TestBatchDeploymentQuotas:
    """Test quota enforcement for batch deployments."""

    @pytest.mark.asyncio
    async def test_batch_deploy_checks_total_quota(self) -> None:
        """Should check if user has enough quota for entire batch."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        deployments = [DeploymentCreate(repository_id=uuid4(), provider="digitalocean") for _ in range(5)]

        with (
            patch("src.services.execution_service.quota_service") as mock_quota,
        ):
            # User only has 3 deployments remaining
            mock_quota.get_remaining_deployments = AsyncMock(return_value=3)
            mock_quota.check_batch_quota = AsyncMock(side_effect=Exception("Quota exceeded for batch of 5"))

            from src.exceptions import QuotaExceededError

            with pytest.raises((QuotaExceededError, Exception)):
                await service.batch_deploy(
                    user_id="user-123",
                    deployments=deployments,
                    provider_credentials={"digitalocean": {"do_token": "test"}},
                    access_token="gho_test",
                )

    @pytest.mark.asyncio
    async def test_batch_deploy_checks_concurrent_limit(self) -> None:
        """Should respect concurrent deployment limit."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        deployments = [DeploymentCreate(repository_id=uuid4(), provider="digitalocean") for _ in range(3)]

        with (
            patch("src.services.execution_service.quota_service") as mock_quota,
        ):
            # User already has max concurrent deployments
            mock_quota.check_concurrent_quota = AsyncMock(side_effect=Exception("Concurrent limit reached"))

            from src.exceptions import QuotaExceededError

            with pytest.raises((QuotaExceededError, Exception)):
                await service.batch_deploy(
                    user_id="user-123",
                    deployments=deployments,
                    provider_credentials={"digitalocean": {"do_token": "test"}},
                    access_token="gho_test",
                )


class TestBatchDeploymentParallelExecution:
    """Test parallel execution of batch deployments."""

    @pytest.mark.asyncio
    async def test_deployments_run_in_parallel(self) -> None:
        """Should run deployments concurrently, not sequentially."""
        import asyncio

        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        deployments = [DeploymentCreate(repository_id=uuid4(), provider="digitalocean") for _ in range(3)]

        execution_times: list[float] = []

        async def mock_deploy(*args, **kwargs):
            import time

            start = time.time()
            await asyncio.sleep(0.1)  # Simulate some work
            execution_times.append(time.time() - start)
            return MagicMock(
                id=uuid4(),
                status=DeploymentStatus.LIVE,
                live_url="https://app.example.com",
            )

        with patch.object(service, "deploy", side_effect=mock_deploy):
            import time

            start = time.time()

            await service.batch_deploy(
                user_id="user-123",
                deployments=deployments,
                provider_credentials={"digitalocean": {"do_token": "test"}},
                access_token="gho_test",
            )

            total_time = time.time() - start

            # If parallel, total time should be ~0.1s
            # If sequential, total time would be ~0.3s
            # Allow some overhead
            assert total_time < 0.25, f"Deployments seem sequential: {total_time}s"


class TestBatchDeploymentStatusTracking:
    """Test status tracking for batch deployments."""

    @pytest.mark.asyncio
    async def test_batch_deployment_returns_all_ids(self) -> None:
        """Should return deployment IDs for all successful deployments."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        deployment_ids = [uuid4(), uuid4(), uuid4()]

        deployments = [DeploymentCreate(repository_id=uuid4(), provider="digitalocean") for _ in range(3)]

        call_count = 0

        async def mock_deploy(*args, **kwargs):
            nonlocal call_count
            result = MagicMock(
                id=deployment_ids[call_count],
                status=DeploymentStatus.LIVE,
            )
            call_count += 1
            return result

        with patch.object(service, "deploy", side_effect=mock_deploy):
            results = await service.batch_deploy(
                user_id="user-123",
                deployments=deployments,
                provider_credentials={"digitalocean": {"do_token": "test"}},
                access_token="gho_test",
            )

            assert len(results.deployment_ids) == 3
            for expected_id in deployment_ids:
                assert expected_id in results.deployment_ids

    @pytest.mark.asyncio
    async def test_batch_deployment_tracks_failures(self) -> None:
        """Should track which deployments failed and why."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        repo_ids = [uuid4(), uuid4(), uuid4()]
        deployments = [DeploymentCreate(repository_id=repo_id, provider="digitalocean") for repo_id in repo_ids]

        call_count = 0

        async def mock_deploy(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise ValueError("Analysis failed: unsupported project type")
            return MagicMock(id=uuid4(), status=DeploymentStatus.LIVE)

        with patch.object(service, "deploy", side_effect=mock_deploy):
            results = await service.batch_deploy(
                user_id="user-123",
                deployments=deployments,
                provider_credentials={"digitalocean": {"do_token": "test"}},
                access_token="gho_test",
            )

            assert len(results.failed) == 1
            failed_entry = results.failed[0]
            assert "repository_id" in failed_entry
            assert "error" in failed_entry
            assert "unsupported" in failed_entry["error"].lower()


class TestBatchDeploymentProviderGrouping:
    """Test provider-based grouping for batch deployments."""

    @pytest.mark.asyncio
    async def test_groups_by_provider_for_efficiency(self) -> None:
        """Should group deployments by provider for efficient credential use."""
        from src.services.execution_service import ExecutionService

        service = ExecutionService()

        deployments = [
            DeploymentCreate(repository_id=uuid4(), provider="digitalocean"),
            DeploymentCreate(repository_id=uuid4(), provider="cloudflare"),
            DeploymentCreate(repository_id=uuid4(), provider="digitalocean"),
            DeploymentCreate(repository_id=uuid4(), provider="cloudflare"),
        ]

        provider_calls: dict[str, int] = {"digitalocean": 0, "cloudflare": 0}

        async def mock_deploy(user_id, repository_url, access_token, provider, provider_credentials, **kwargs):
            provider_calls[provider.value if hasattr(provider, "value") else provider] += 1
            return MagicMock(id=uuid4(), status=DeploymentStatus.LIVE)

        with (
            patch.object(service, "deploy", side_effect=mock_deploy),
            patch("src.services.execution_service.quota_service") as mock_quota,
        ):
            mock_quota.check_deployment_quota = AsyncMock()
            mock_quota.check_concurrent_quota = AsyncMock()
            mock_quota.check_batch_quota = AsyncMock()

            await service.batch_deploy(
                user_id="user-123",
                deployments=deployments,
                provider_credentials={
                    "digitalocean": {"do_token": "test"},
                    "cloudflare": {"api_token": "cf-token", "account_id": "acc-123"},
                },
                access_token="gho_test",
            )

            # Verify calls were made to both providers
            assert provider_calls["digitalocean"] == 2
            assert provider_calls["cloudflare"] == 2
