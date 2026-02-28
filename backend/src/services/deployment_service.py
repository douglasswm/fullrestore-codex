"""
Deployment service - PostgreSQL-backed.
Migrated from Redis (T090) to PostgreSQL for ACID compliance.
"""

import logging
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from src.models.deployment import DeploymentStatus
from src.repositories.deployment_repository import deployment_repository

logger = logging.getLogger(__name__)


class DeploymentRecord(BaseModel):
    """Deployment record for API responses."""

    id: UUID
    user_id: UUID
    repository_id: UUID | None
    provider: str
    region: str | None = None
    status: DeploymentStatus
    live_url: str | None = None
    error_message: str | None = None
    terraform_state_key: str | None = None
    deployment_intent: dict[str, Any] = {}
    outputs: dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime | None = None
    deployed_at: datetime | None = None
    destroyed_at: datetime | None = None
    repository_url: str | None = None  # From JOIN with repositories
    branch: str | None = None  # From deployments.branch

    @classmethod
    def from_db_row(cls, row: dict[str, Any]) -> "DeploymentRecord":
        """Create from database row."""
        return cls(
            id=row["id"],
            user_id=row["user_id"],
            repository_id=row.get("repository_id"),
            provider=row["provider"],
            region=row.get("deployment_intent", {}).get("region"),
            status=DeploymentStatus(row["status"]),
            live_url=row.get("live_url"),
            error_message=row.get("error_message"),
            terraform_state_key=row.get("terraform_state_key"),
            deployment_intent=row.get("deployment_intent") or {},
            outputs=row.get("outputs") or {},
            created_at=row["created_at"],
            updated_at=row.get("updated_at"),
            deployed_at=row.get("deployed_at"),
            destroyed_at=row.get("destroyed_at"),
            repository_url=row.get("repository_url"),
            branch=row.get("branch"),
        )


class DeploymentService:
    """Service for deployment operations - PostgreSQL backed."""

    async def create_deployment(
        self,
        user_id: UUID,
        repository_id: UUID,
        provider: str,
        deployment_intent: dict[str, Any],
        commit_sha: str | None = None,
    ) -> DeploymentRecord:
        """Create a new deployment.

        Args:
            user_id: User ID
            repository_id: Repository ID
            provider: Cloud provider
            deployment_intent: Full intent
            commit_sha: Git commit

        Returns:
            Created deployment record
        """
        row = await deployment_repository.create(
            user_id=user_id,
            repository_id=repository_id,
            provider=provider,
            deployment_intent=deployment_intent,
            commit_sha=commit_sha,
        )
        logger.info(f"Created deployment {row['id']} for user {user_id}")
        return DeploymentRecord.from_db_row(row)

    async def get_deployment(self, deployment_id: str | UUID) -> DeploymentRecord | None:
        """Get deployment by ID.

        Args:
            deployment_id: Deployment ID (str or UUID)

        Returns:
            Deployment record or None
        """
        if isinstance(deployment_id, str):
            deployment_id = UUID(deployment_id)

        row = await deployment_repository.get_by_id(deployment_id)
        return DeploymentRecord.from_db_row(row) if row else None

    async def get_user_deployments(
        self,
        user_id: str | UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[DeploymentRecord]:
        """Get deployments for a user.

        Args:
            user_id: User ID
            limit: Max records
            offset: Pagination offset

        Returns:
            List of deployments
        """
        if isinstance(user_id, str):
            user_id = UUID(user_id)

        rows = await deployment_repository.get_by_user(
            user_id=user_id,
            limit=limit,
            offset=offset,
        )
        return [DeploymentRecord.from_db_row(row) for row in rows]

    async def update_deployment_status(
        self,
        deployment_id: str | UUID,
        status: DeploymentStatus,
        live_url: str | None = None,
        error_message: str | None = None,
        outputs: dict[str, Any] | None = None,
        terraform_state_key: str | None = None,
        deployment_intent: dict[str, Any] | None = None,
    ) -> DeploymentRecord | None:
        """Update deployment status.

        Args:
            deployment_id: Deployment ID
            status: New status
            live_url: Live URL on success
            error_message: Error on failure
            outputs: Terraform outputs
            terraform_state_key: S3 state key
            deployment_intent: Generated deployment intent

        Returns:
            Updated deployment or None
        """
        if isinstance(deployment_id, str):
            deployment_id = UUID(deployment_id)

        row = await deployment_repository.update_status(
            deployment_id=deployment_id,
            status=status,
            live_url=live_url,
            error_message=error_message,
            terraform_state_key=terraform_state_key,
            outputs=outputs,
            deployment_intent=deployment_intent,
        )

        if row:
            logger.info(f"Updated deployment {deployment_id} to status {status.value}")
            return DeploymentRecord.from_db_row(row)
        return None

    async def delete_deployment(self, deployment_id: str | UUID, user_id: str | UUID) -> bool:
        """Delete a deployment after verifying ownership.

        Args:
            deployment_id: Deployment ID
            user_id: User ID (used to verify ownership before deletion)

        Returns:
            True if deleted, False if not found or not owned by user
        """
        if isinstance(deployment_id, str):
            deployment_id = UUID(deployment_id)
        if isinstance(user_id, str):
            user_id = UUID(user_id)

        # Verify ownership before deletion to prevent IDOR
        deployment = await deployment_repository.get_by_id(deployment_id)
        if not deployment:
            logger.warning(f"Deployment {deployment_id} not found for deletion")
            return False
        if deployment["user_id"] != user_id:
            logger.warning(
                f"User {user_id} attempted to delete deployment {deployment_id} owned by {deployment['user_id']}"
            )
            return False

        return await deployment_repository.delete(deployment_id)

    # Legacy compatibility methods for Redis-based API
    async def save_deployment(self, deployment: Any) -> None:
        """Legacy method - redirects to update_deployment_status."""
        logger.warning("save_deployment is deprecated, use update_deployment_status")
        await self.update_deployment_status(
            deployment_id=deployment.id,
            status=deployment.status,
            live_url=deployment.live_url,
            error_message=deployment.error_message,
        )

    # =========================================================================
    # GitOps Operations
    # =========================================================================

    async def update_gitops_fields(
        self,
        deployment_id: str | UUID,
        use_gitops: bool | None = None,
        gitops_branch: str | None = None,
        pull_request_number: int | None = None,
        pull_request_url: str | None = None,
        pull_request_status: str | None = None,
        last_plan_output: str | None = None,
        last_plan_status: str | None = None,
        correction_attempts: int | None = None,
    ) -> DeploymentRecord | None:
        """Update GitOps-related fields for a deployment.

        Args:
            deployment_id: Deployment ID
            use_gitops: Whether GitOps is enabled
            gitops_branch: Branch name for GitOps PR
            pull_request_number: GitHub PR number
            pull_request_url: GitHub PR URL
            pull_request_status: PR status (open, merged, closed)
            last_plan_output: Last Atlantis plan output
            last_plan_status: Last plan status (success, failure)
            correction_attempts: Number of AI correction attempts

        Returns:
            Updated deployment or None
        """
        if isinstance(deployment_id, str):
            deployment_id = UUID(deployment_id)

        row = await deployment_repository.update_gitops_fields(
            deployment_id=deployment_id,
            use_gitops=use_gitops,
            gitops_branch=gitops_branch,
            pull_request_number=pull_request_number,
            pull_request_url=pull_request_url,
            pull_request_status=pull_request_status,
            last_plan_output=last_plan_output,
            last_plan_status=last_plan_status,
            correction_attempts=correction_attempts,
        )

        if row:
            logger.info(f"Updated GitOps fields for deployment {deployment_id}")
            return DeploymentRecord.from_db_row(row)
        return None

    async def get_by_pr_number(
        self,
        repo_full_name: str,
        pr_number: int,
    ) -> DeploymentRecord | None:
        """Get deployment by PR number (for Atlantis webhooks).

        Args:
            repo_full_name: GitHub repo full name (owner/repo)
            pr_number: Pull request number

        Returns:
            Deployment record or None
        """
        row = await deployment_repository.get_by_pr_number(
            repo_full_name=repo_full_name,
            pr_number=pr_number,
        )
        return DeploymentRecord.from_db_row(row) if row else None

    async def increment_correction_attempts(
        self,
        deployment_id: str | UUID,
    ) -> int:
        """Increment the correction attempts counter.

        Args:
            deployment_id: Deployment ID

        Returns:
            New correction attempts count
        """
        if isinstance(deployment_id, str):
            deployment_id = UUID(deployment_id)

        return await deployment_repository.increment_correction_attempts(deployment_id)

    # =========================================================================
    # Security Scan Operations
    # =========================================================================

    async def update_security_scan(
        self,
        deployment_id: str | UUID,
        security_scan_status: str,
        security_issues_count: int | None = None,
    ) -> DeploymentRecord | None:
        """Update security scan status for a deployment.

        Args:
            deployment_id: Deployment ID
            security_scan_status: Scan status (passed, warning, error, unavailable)
            security_issues_count: Number of issues found (optional)

        Returns:
            Updated deployment or None
        """
        if isinstance(deployment_id, str):
            deployment_id = UUID(deployment_id)

        row = await deployment_repository.update_security_scan(
            deployment_id=deployment_id,
            security_scan_status=security_scan_status,
            security_issues_count=security_issues_count,
        )

        if row:
            logger.info(f"Updated security scan for deployment {deployment_id}: {security_scan_status}")
            return DeploymentRecord.from_db_row(row)
        return None


# Singleton instance
deployment_service = DeploymentService()
