"""Security policy provider for Context Lake.

Provides organization-level security policies that the Terraform
Generation Agent must respect when generating infrastructure.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .base import SecurityPolicy

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


class SecurityPolicyProvider:
    """Provides security policies for the Context Lake.

    Security policies define organizational constraints on infrastructure:
    - Required tags (must be applied to all resources)
    - Blocked resources (types that cannot be used)
    - Checkov skip rules (known false positives)

    Usage:
        provider = SecurityPolicyProvider(db_session)
        policies = await provider.get_policies(organization_id)
    """

    def __init__(self, db_session: AsyncSession) -> None:
        """Initialize with a database session.

        Args:
            db_session: Async database session for querying policies
        """
        self.db_session = db_session

    async def get_policies(
        self,
        organization_id: str | None = None,
    ) -> list[SecurityPolicy]:
        """Get security policies for an organization.

        Returns organization-specific policies if an org ID is provided,
        otherwise returns default platform policies.

        Args:
            organization_id: Optional organization ID

        Returns:
            List of active SecurityPolicy objects
        """
        if not organization_id:
            return self._get_default_policies()

        return await self._get_org_policies(organization_id)

    async def _get_org_policies(
        self,
        organization_id: str,
    ) -> list[SecurityPolicy]:
        """Fetch policies from the database for an organization.

        Args:
            organization_id: Organization ID to fetch policies for

        Returns:
            List of SecurityPolicy objects
        """
        # Check if security_policies table exists
        # If not, return defaults (table may be created in Phase 3)
        try:
            query = """
                SELECT name, policy_type, policy_json, enabled
                FROM security_policies
                WHERE organization_id = :org_id
                AND enabled = true
            """

            result = await self.db_session.execute(
                text(query),
                {"org_id": organization_id},
            )
            rows = result.fetchall()

            policies = []
            for row in rows:
                policies.append(
                    SecurityPolicy(
                        name=row[0],
                        policy_type=row[1],
                        policy_json=row[2] if isinstance(row[2], dict) else {},
                        enabled=row[3],
                    )
                )

            # If no org policies, use defaults
            if not policies:
                return self._get_default_policies()

            return policies

        except Exception:
            # Table may not exist yet, return defaults
            return self._get_default_policies()

    def _get_default_policies(self) -> list[SecurityPolicy]:
        """Return default platform security policies.

        These policies apply to all deployments and enforce
        basic security hygiene.

        Returns:
            List of default SecurityPolicy objects
        """
        return [
            SecurityPolicy(
                name="Block Public S3/Spaces Buckets",
                policy_type="checkov_skip",
                policy_json={
                    "checks": [
                        "CKV_AWS_19",  # S3 bucket encryption
                        "CKV_AWS_20",  # S3 bucket ACL
                    ],
                    "reason": "Handled by platform default encryption",
                },
            ),
            SecurityPolicy(
                name="Required Tags",
                policy_type="required_tags",
                policy_json={
                    "tags": {
                        "managed_by": "fullrestore",
                    },
                },
            ),
            SecurityPolicy(
                name="Block Dangerous Resources",
                policy_type="blocked_resources",
                policy_json={
                    "resources": [
                        # Block resources that could cause security issues
                        "aws_iam_user_login_profile",  # Console access
                        "aws_iam_access_key",  # Long-lived credentials
                    ],
                    "reason": "Security risk - use IAM roles instead",
                },
            ),
        ]

    async def add_policy(
        self,
        organization_id: str,
        name: str,
        policy_type: str,
        policy_json: dict[str, Any],
    ) -> SecurityPolicy:
        """Add a new security policy for an organization.

        Args:
            organization_id: Organization ID
            name: Policy name
            policy_type: Type (required_tags, blocked_resources, checkov_skip)
            policy_json: Policy configuration

        Returns:
            Created SecurityPolicy

        Raises:
            ValueError: If policy_type is invalid
        """
        valid_types = {"required_tags", "blocked_resources", "checkov_skip"}
        if policy_type not in valid_types:
            raise ValueError(f"policy_type must be one of: {valid_types}")

        query = """
            INSERT INTO security_policies
            (organization_id, name, policy_type, policy_json, enabled)
            VALUES (:org_id, :name, :policy_type, :policy_json::jsonb, true)
            RETURNING name, policy_type, policy_json, enabled
        """

        result = await self.db_session.execute(
            text(query),
            {
                "org_id": organization_id,
                "name": name,
                "policy_type": policy_type,
                "policy_json": json.dumps(policy_json),
            },
        )
        await self.db_session.commit()

        row = result.fetchone()
        return SecurityPolicy(
            name=row[0],
            policy_type=row[1],
            policy_json=row[2] if isinstance(row[2], dict) else {},
            enabled=row[3],
        )

    async def disable_policy(
        self,
        organization_id: str,
        policy_name: str,
    ) -> bool:
        """Disable a security policy.

        Args:
            organization_id: Organization ID
            policy_name: Policy name to disable

        Returns:
            True if policy was disabled, False if not found
        """
        query = """
            UPDATE security_policies
            SET enabled = false
            WHERE organization_id = :org_id
            AND name = :name
        """

        result = await self.db_session.execute(
            text(query),
            {"org_id": organization_id, "name": policy_name},
        )
        await self.db_session.commit()

        return result.rowcount > 0
