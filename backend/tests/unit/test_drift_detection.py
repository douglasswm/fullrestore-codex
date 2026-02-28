"""
Unit tests for drift detection functionality.
T122 [US3] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestDriftDetection:
    """Tests for infrastructure drift detection."""

    @pytest.fixture
    def sample_expected_state(self):
        """Expected state from Terraform."""
        return {
            "name": "my-app",
            "region": "nyc3",
            "instance_size": "basic-xxs",
            "env_count": 5,
            "domain": "my-app.ondigitalocean.app",
        }

    @pytest.fixture
    def sample_actual_state(self):
        """Actual state from provider API."""
        return {
            "name": "my-app",
            "region": "nyc3",
            "instance_size": "basic-xs",  # Drifted - was xxs
            "env_count": 3,  # Drifted - was 5
            "domain": "my-app.ondigitalocean.app",
        }

    @pytest.mark.asyncio
    async def test_detect_no_drift(self, sample_expected_state):
        """Should return no drift when states match."""
        from src.services.state_service import StateService

        service = StateService(MagicMock())

        drift = await service.detect_drift(
            expected_state=sample_expected_state,
            actual_state=sample_expected_state,  # Same state
        )

        assert drift.has_drift is False
        assert len(drift.differences) == 0

    @pytest.mark.asyncio
    async def test_detect_drift_single_field(self, sample_expected_state):
        """Should detect drift in a single field."""
        from src.services.state_service import StateService

        service = StateService(MagicMock())

        actual = sample_expected_state.copy()
        actual["instance_size"] = "basic-xs"  # Changed

        drift = await service.detect_drift(
            expected_state=sample_expected_state,
            actual_state=actual,
        )

        assert drift.has_drift is True
        assert len(drift.differences) == 1
        assert drift.differences[0].field == "instance_size"
        assert drift.differences[0].expected == "basic-xxs"
        assert drift.differences[0].actual == "basic-xs"

    @pytest.mark.asyncio
    async def test_detect_drift_multiple_fields(self, sample_expected_state, sample_actual_state):
        """Should detect drift in multiple fields."""
        from src.services.state_service import StateService

        service = StateService(MagicMock())

        drift = await service.detect_drift(
            expected_state=sample_expected_state,
            actual_state=sample_actual_state,
        )

        assert drift.has_drift is True
        assert len(drift.differences) == 2

        field_names = [d.field for d in drift.differences]
        assert "instance_size" in field_names
        assert "env_count" in field_names

    @pytest.mark.asyncio
    async def test_detect_drift_missing_field_in_actual(self, sample_expected_state):
        """Should detect when field is missing in actual state."""
        from src.services.state_service import StateService

        service = StateService(MagicMock())

        actual = sample_expected_state.copy()
        del actual["domain"]  # Field removed

        drift = await service.detect_drift(
            expected_state=sample_expected_state,
            actual_state=actual,
        )

        assert drift.has_drift is True
        diff = next(d for d in drift.differences if d.field == "domain")
        assert diff.actual is None

    @pytest.mark.asyncio
    async def test_detect_drift_extra_field_in_actual(self, sample_expected_state):
        """Should detect when unexpected field exists in actual state."""
        from src.services.state_service import StateService

        service = StateService(MagicMock())

        actual = sample_expected_state.copy()
        actual["unexpected_field"] = "surprise"

        drift = await service.detect_drift(
            expected_state=sample_expected_state,
            actual_state=actual,
        )

        # Extra fields may or may not be considered drift depending on configuration
        # By default, we track them but don't necessarily flag as drift
        assert "unexpected_field" in drift.extra_fields

    @pytest.mark.asyncio
    async def test_compare_deployment_with_provider(self):
        """Should compare deployment's expected state with provider's actual state."""
        from src.services.state_service import StateService

        mock_db = MagicMock()
        service = StateService(mock_db)

        deployment_id = "deploy-123"
        expected_state = {"name": "app", "size": "small"}
        actual_state = {"name": "app", "size": "medium"}

        with (
            patch.object(service, "_get_terraform_state", new_callable=AsyncMock) as mock_tf,
            patch.object(service, "_fetch_provider_state", new_callable=AsyncMock) as mock_provider,
        ):
            mock_tf.return_value = expected_state
            mock_provider.return_value = actual_state

            drift = await service.check_deployment_drift(deployment_id)

            assert drift.has_drift is True
            mock_tf.assert_called_once_with(deployment_id)

    @pytest.mark.asyncio
    async def test_drift_check_stores_result(self):
        """Should store drift check result in database."""
        from src.services.state_service import StateService

        mock_db = MagicMock()
        mock_db.commit = AsyncMock()
        service = StateService(mock_db)

        with (
            patch.object(service, "_get_terraform_state", new_callable=AsyncMock) as mock_tf,
            patch.object(service, "_fetch_provider_state", new_callable=AsyncMock) as mock_provider,
            patch.object(service, "_store_drift_result", new_callable=AsyncMock) as mock_store,
        ):
            mock_tf.return_value = {"size": "small"}
            mock_provider.return_value = {"size": "large"}

            await service.check_deployment_drift("deploy-123")

            mock_store.assert_called_once()

    @pytest.mark.asyncio
    async def test_batch_drift_check(self):
        """Should check drift for multiple deployments."""
        from src.services.state_service import StateService

        mock_db = MagicMock()
        service = StateService(mock_db)

        deployment_ids = ["deploy-1", "deploy-2", "deploy-3"]

        with patch.object(service, "check_deployment_drift", new_callable=AsyncMock) as mock_check:
            mock_check.return_value = MagicMock(has_drift=False)

            results = await service.batch_check_drift(deployment_ids)

            assert len(results) == 3
            assert mock_check.call_count == 3

    @pytest.mark.asyncio
    async def test_drift_summary_for_user(self):
        """Should generate drift summary for all user deployments."""
        from src.services.state_service import StateService

        mock_db = MagicMock()
        service = StateService(mock_db)

        with patch.object(service, "_get_user_drift_results", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = [
                MagicMock(deployment_id="d1", has_drift=True),
                MagicMock(deployment_id="d2", has_drift=False),
                MagicMock(deployment_id="d3", has_drift=True),
            ]

            summary = await service.get_drift_summary("user-123")

            assert summary.total_deployments == 3
            assert summary.drifted_count == 2
            assert summary.healthy_count == 1


class TestDriftNotifications:
    """Tests for drift-related notifications."""

    @pytest.mark.asyncio
    async def test_notify_on_drift_detection(self):
        """Should send notification when drift is detected."""
        from src.services.state_service import StateService

        mock_db = MagicMock()
        service = StateService(mock_db)

        with (
            patch.object(service, "_get_terraform_state", new_callable=AsyncMock) as mock_tf,
            patch.object(service, "_fetch_provider_state", new_callable=AsyncMock) as mock_provider,
            patch.object(service, "_store_drift_result", new_callable=AsyncMock),
            patch("src.services.state_service.notification_service") as mock_notif_svc,
        ):
            mock_tf.return_value = {"size": "small"}
            mock_provider.return_value = {"size": "large"}
            mock_notif_svc.send_drift_alert = AsyncMock()

            await service.check_deployment_drift("deploy-123", notify_on_drift=True)

            mock_notif_svc.send_drift_alert.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_notification_when_no_drift(self):
        """Should not send notification when no drift detected."""
        from src.services.state_service import StateService

        mock_db = MagicMock()
        service = StateService(mock_db)

        with (
            patch.object(service, "_get_terraform_state", new_callable=AsyncMock) as mock_tf,
            patch.object(service, "_fetch_provider_state", new_callable=AsyncMock) as mock_provider,
            patch("src.services.state_service.notification_service") as mock_notif_svc,
        ):
            mock_tf.return_value = {"size": "small"}
            mock_provider.return_value = {"size": "small"}  # No drift
            mock_notif_svc.send_drift_alert = AsyncMock()

            await service.check_deployment_drift("deploy-123", notify_on_drift=True)

            mock_notif_svc.send_drift_alert.assert_not_called()
