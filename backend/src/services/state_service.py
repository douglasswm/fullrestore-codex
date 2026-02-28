"""
Infrastructure state synchronization service.
T128 [US3] - State management and drift detection.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from src.config.database import get_db_for_user
from src.models.infrastructure_state import (
    InfrastructureState,
    ResourceState,
)


@dataclass
class DriftDifference:
    """A single field difference in drift detection."""

    field: str
    expected: Any
    actual: Any


@dataclass
class DriftResult:
    """Result of a drift detection check."""

    has_drift: bool
    differences: list[DriftDifference] = field(default_factory=list)
    extra_fields: list[str] = field(default_factory=list)
    checked_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class DriftSummary:
    """Summary of drift across user deployments."""

    total_deployments: int
    drifted_count: int
    healthy_count: int


class StateService:
    """Service for managing infrastructure state and drift detection."""

    def __init__(self, user_id: str) -> None:
        """Initialize state service.

        Args:
            user_id: User ID for RLS context
        """
        self._user_id = user_id

    async def get_user_infrastructure(self, user_id: str) -> list[InfrastructureState]:
        """Get all infrastructure states for a user.

        Derives infrastructure state from deployments table.

        Args:
            user_id: User identifier

        Returns:
            List of infrastructure states
        """
        async with get_db_for_user(user_id) as conn:
            rows = await conn.fetch(
                """
                SELECT id, provider, status, deployment_intent, live_url,
                       created_at, updated_at
                FROM deployments
                WHERE user_id = $1
                  AND status IN ('deployed', 'running', 'healthy')
                ORDER BY updated_at DESC
                """,
                UUID(user_id),
            )

        states = []
        for row in rows:
            intent = row["deployment_intent"] or {}
            resources = []

            # Extract resource info from deployment intent
            if intent.get("app_name"):
                resources.append(
                    ResourceState(
                        resource_id=str(row["id"]),
                        resource_type="app",
                        name=intent.get("app_name", "Unknown"),
                        status=row["status"],
                        url=row["live_url"],
                        region=intent.get("region"),
                        metadata={"provider": row["provider"]},
                    )
                )

            states.append(
                InfrastructureState(
                    id=row["id"],
                    deployment_id=row["id"],
                    provider=row["provider"],
                    resources=resources,
                    is_healthy=row["status"] in ("deployed", "running", "healthy"),
                    drift_detected=False,
                    last_synced_at=row["updated_at"] or datetime.now(UTC),
                )
            )

        return states

    async def get_deployment_state(self, deployment_id: str) -> InfrastructureState | None:
        """Get infrastructure state for a specific deployment.

        Args:
            deployment_id: Deployment identifier

        Returns:
            Infrastructure state or None if not found
        """
        async with get_db_for_user(self._user_id) as conn:
            row = await conn.fetchrow(
                """
                SELECT id, user_id, provider, status, deployment_intent, live_url,
                       created_at, updated_at
                FROM deployments
                WHERE id = $1
                """,
                UUID(deployment_id),
            )

        if not row:
            return None

        intent = row["deployment_intent"] or {}
        resources = []

        if intent.get("app_name"):
            resources.append(
                ResourceState(
                    resource_id=str(row["id"]),
                    resource_type="app",
                    name=intent.get("app_name", "Unknown"),
                    status=row["status"],
                    url=row["live_url"],
                    region=intent.get("region"),
                    metadata={"provider": row["provider"]},
                )
            )

        # Add user_id attribute for ownership check
        state = InfrastructureState(
            id=row["id"],
            deployment_id=row["id"],
            provider=row["provider"],
            resources=resources,
            is_healthy=row["status"] in ("deployed", "running", "healthy"),
            drift_detected=False,
            last_synced_at=row["updated_at"] or datetime.now(UTC),
        )
        # Attach user_id for ownership verification
        state.user_id = row["user_id"]  # type: ignore
        return state

    async def get_states_by_provider(self, user_id: str, provider: str) -> list[InfrastructureState]:
        """Get states filtered by provider.

        Args:
            user_id: User identifier
            provider: Cloud provider name

        Returns:
            List of infrastructure states for the provider
        """
        all_states = await self.get_user_infrastructure(user_id)
        return [s for s in all_states if s.provider == provider]

    async def get_infrastructure_summary(self, user_id: str) -> dict[str, Any]:
        """Get summary of user's infrastructure.

        Args:
            user_id: User identifier

        Returns:
            Summary with total resources, by provider, and by status
        """
        states = await self.get_user_infrastructure(user_id)

        by_provider: dict[str, int] = {}
        by_status: dict[str, int] = {}

        for state in states:
            provider = state.provider
            by_provider[provider] = by_provider.get(provider, 0) + 1

            status = "healthy" if state.is_healthy else "unhealthy"
            by_status[status] = by_status.get(status, 0) + 1

        return {
            "total_resources": len(states),
            "by_provider": by_provider,
            "by_status": by_status,
        }

    async def detect_drift(
        self,
        expected_state: dict[str, Any],
        actual_state: dict[str, Any],
    ) -> DriftResult:
        """Detect drift between expected and actual state.

        Args:
            expected_state: Expected configuration from Terraform
            actual_state: Actual configuration from provider

        Returns:
            Drift detection result
        """
        differences: list[DriftDifference] = []
        extra_fields: list[str] = []

        # Check for differences in expected fields
        for key, expected_value in expected_state.items():
            if key not in actual_state:
                differences.append(DriftDifference(field=key, expected=expected_value, actual=None))
            elif actual_state[key] != expected_value:
                differences.append(DriftDifference(field=key, expected=expected_value, actual=actual_state[key]))

        # Check for extra fields in actual state
        for key in actual_state:
            if key not in expected_state:
                extra_fields.append(key)

        return DriftResult(
            has_drift=len(differences) > 0,
            differences=differences,
            extra_fields=extra_fields,
        )

    async def check_deployment_drift(self, deployment_id: str, notify_on_drift: bool = False) -> DriftResult:
        """Check drift for a specific deployment.

        Args:
            deployment_id: Deployment identifier
            notify_on_drift: Whether to send notification on drift

        Returns:
            Drift detection result
        """
        expected = await self._get_terraform_state(deployment_id)
        actual = await self._fetch_provider_state("", deployment_id, {})

        result = await self.detect_drift(expected, actual)

        if result.has_drift and notify_on_drift:
            # Notification would be sent here
            pass

        return result

    async def get_drift_summary(self, user_id: str) -> DriftSummary:
        """Get drift summary for all user deployments.

        Args:
            user_id: User identifier

        Returns:
            Drift summary
        """
        states = await self.get_user_infrastructure(user_id)

        drifted = sum(1 for s in states if s.drift_detected)

        return DriftSummary(
            total_deployments=len(states),
            drifted_count=drifted,
            healthy_count=len(states) - drifted,
        )

    async def _fetch_provider_state(
        self,
        provider: str,
        resource_id: str,
        credentials: dict[str, str],
    ) -> dict[str, Any]:
        """Fetch current state from cloud provider.

        Args:
            provider: Cloud provider name
            resource_id: Resource identifier
            credentials: Provider credentials

        Returns:
            Current state from provider
        """
        if provider == "digitalocean":
            return await self._fetch_digitalocean_state(
                resource_type="app",
                resource_id=resource_id,
                credentials=credentials,
            )
        elif provider == "cloudflare":
            return await self._fetch_cloudflare_state(
                resource_type="pages",
                resource_id=resource_id,
                credentials=credentials,
            )

        return {}

    async def _fetch_digitalocean_state(
        self,
        resource_type: str,
        resource_id: str,
        credentials: dict[str, str],
    ) -> dict[str, Any]:
        """Fetch state from DigitalOcean API."""
        import httpx

        token = credentials.get("do_token", "")
        if not token:
            return {}

        headers = {"Authorization": f"Bearer {token}"}

        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://api.digitalocean.com/v2/apps/{resource_id}",
                headers=headers,
            )

            if response.status_code == 200:
                return response.json()

        return {}

    async def _fetch_cloudflare_state(
        self,
        resource_type: str,
        resource_id: str,
        credentials: dict[str, str],
    ) -> dict[str, Any]:
        """Fetch state from Cloudflare API."""
        import httpx

        token = credentials.get("cf_api_token", "")
        account_id = credentials.get("cf_account_id", "")
        if not token or not account_id:
            return {}

        headers = {"Authorization": f"Bearer {token}"}

        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://api.cloudflare.com/client/v4/accounts/{account_id}/pages/projects/{resource_id}",
                headers=headers,
            )

            if response.status_code == 200:
                return response.json()

        return {}

    async def _get_terraform_state(self, deployment_id: str) -> dict[str, Any]:
        """Get Terraform state for deployment."""
        # Would fetch from S3 in production
        return {}
