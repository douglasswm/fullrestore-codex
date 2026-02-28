"""PostgreSQL repository for deployments."""

import logging
from typing import Any, ClassVar
from uuid import UUID

from src.config.database import get_db
from src.models.deployment import DeploymentStatus

logger = logging.getLogger(__name__)


class DeploymentRepository:
    """Repository for deployment persistence in PostgreSQL."""

    # Pagination limits to prevent DoS attacks
    MAX_LIMIT: ClassVar[int] = 100
    DEFAULT_LIMIT: ClassVar[int] = 20

    async def create(
        self,
        user_id: UUID,
        repository_id: UUID,
        provider: str,
        deployment_intent: dict[str, Any],
        commit_sha: str | None = None,
    ) -> dict[str, Any]:
        """Create a new deployment record.

        Args:
            user_id: User ID
            repository_id: Repository ID
            provider: Cloud provider name
            deployment_intent: Full intent JSON
            commit_sha: Git commit SHA

        Returns:
            Created deployment record
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO deployments (
                    user_id, repository_id, provider, status,
                    deployment_intent, commit_sha, created_at, updated_at
                )
                VALUES ($1, $2, $3, $4, $5, $6, NOW(), NOW())
                RETURNING *
                """,
                user_id,
                repository_id,
                provider,
                DeploymentStatus.PENDING.value,
                deployment_intent,
                commit_sha,
            )
            return dict(row)

    async def get_by_id(self, deployment_id: UUID) -> dict[str, Any] | None:
        """Get deployment by ID.

        Args:
            deployment_id: Deployment UUID

        Returns:
            Deployment record or None
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                SELECT d.*, r.github_full_name as repository_url
                FROM deployments d
                LEFT JOIN repositories r ON d.repository_id = r.id
                WHERE d.id = $1
                """,
                deployment_id,
            )
            return dict(row) if row else None

    async def get_by_user(
        self,
        user_id: UUID,
        limit: int = 20,
        offset: int = 0,
        status: DeploymentStatus | None = None,
    ) -> list[dict[str, Any]]:
        """Get deployments for a user.

        Args:
            user_id: User ID
            limit: Max records to return (clamped to MAX_LIMIT)
            offset: Pagination offset (must be non-negative)
            status: Optional status filter

        Returns:
            List of deployment records
        """
        # Validate and clamp pagination parameters to prevent DoS
        limit = max(1, min(limit, self.MAX_LIMIT))
        offset = max(0, offset)

        async with get_db() as conn:
            if status:
                rows = await conn.fetch(
                    """
                    SELECT d.*, r.github_full_name as repository_url
                    FROM deployments d
                    LEFT JOIN repositories r ON d.repository_id = r.id
                    WHERE d.user_id = $1 AND d.status = $2
                    ORDER BY d.created_at DESC
                    LIMIT $3 OFFSET $4
                    """,
                    user_id,
                    status.value,
                    limit,
                    offset,
                )
            else:
                rows = await conn.fetch(
                    """
                    SELECT d.*, r.github_full_name as repository_url
                    FROM deployments d
                    LEFT JOIN repositories r ON d.repository_id = r.id
                    WHERE d.user_id = $1
                    ORDER BY d.created_at DESC
                    LIMIT $2 OFFSET $3
                    """,
                    user_id,
                    limit,
                    offset,
                )
            return [dict(row) for row in rows]

    async def update_status(
        self,
        deployment_id: UUID,
        status: DeploymentStatus,
        live_url: str | None = None,
        error_message: str | None = None,
        terraform_state_key: str | None = None,
        outputs: dict[str, Any] | None = None,
        deployment_intent: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Update deployment status.

        Args:
            deployment_id: Deployment ID
            status: New status
            live_url: Live URL (on success)
            error_message: Error message (on failure)
            terraform_state_key: S3 key for state file
            outputs: Terraform outputs (stored as JSONB)
            deployment_intent: Generated deployment intent (stored as JSONB)

        Returns:
            Updated deployment or None
        """
        async with get_db() as conn:
            # Build dynamic update
            updates = ["status = $2", "updated_at = NOW()"]
            params: list[Any] = [deployment_id, status.value]
            param_idx = 3

            if live_url is not None:
                updates.append(f"live_url = ${param_idx}")
                params.append(live_url)
                param_idx += 1

            if error_message is not None:
                updates.append(f"error_message = ${param_idx}")
                params.append(error_message)
                param_idx += 1

            if terraform_state_key is not None:
                updates.append(f"terraform_state_key = ${param_idx}")
                params.append(terraform_state_key)
                param_idx += 1

            if outputs is not None:
                updates.append(f"outputs = ${param_idx}")
                params.append(outputs)
                param_idx += 1

            if deployment_intent is not None:
                updates.append(f"deployment_intent = ${param_idx}")
                params.append(deployment_intent)
                param_idx += 1

            if status == DeploymentStatus.LIVE:
                updates.append("deployed_at = NOW()")
            elif status == DeploymentStatus.DESTROYED:
                updates.append("destroyed_at = NOW()")

            query = f"""
                UPDATE deployments
                SET {", ".join(updates)}
                WHERE id = $1
                RETURNING *
            """

            row = await conn.fetchrow(query, *params)
            return dict(row) if row else None

    async def delete(self, deployment_id: UUID) -> bool:
        """Delete a deployment.

        Args:
            deployment_id: Deployment ID

        Returns:
            True if deleted
        """
        async with get_db() as conn:
            result = await conn.execute(
                "DELETE FROM deployments WHERE id = $1",
                deployment_id,
            )
            return str(result) == "DELETE 1"

    async def count_by_user(self, user_id: UUID) -> int:
        """Count deployments for quota checking.

        Args:
            user_id: User ID

        Returns:
            Count of active deployments
        """
        async with get_db() as conn:
            result = await conn.fetchval(
                """
                SELECT COUNT(*) FROM deployments
                WHERE user_id = $1 AND status NOT IN ($2, $3)
                """,
                user_id,
                DeploymentStatus.DESTROYED.value,
                DeploymentStatus.FAILED.value,
            )
            return int(result) if result else 0

    # =========================================================================
    # GitOps Operations
    # =========================================================================

    async def update_gitops_fields(
        self,
        deployment_id: UUID,
        use_gitops: bool | None = None,
        gitops_branch: str | None = None,
        pull_request_number: int | None = None,
        pull_request_url: str | None = None,
        pull_request_status: str | None = None,
        last_plan_output: str | None = None,
        last_plan_status: str | None = None,
        correction_attempts: int | None = None,
    ) -> dict[str, Any] | None:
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
        async with get_db() as conn:
            updates = ["updated_at = NOW()"]
            params: list[Any] = [deployment_id]
            param_idx = 2

            if use_gitops is not None:
                updates.append(f"use_gitops = ${param_idx}")
                params.append(use_gitops)
                param_idx += 1

            if gitops_branch is not None:
                updates.append(f"gitops_branch = ${param_idx}")
                params.append(gitops_branch)
                param_idx += 1

            if pull_request_number is not None:
                updates.append(f"pull_request_number = ${param_idx}")
                params.append(pull_request_number)
                param_idx += 1

            if pull_request_url is not None:
                updates.append(f"pull_request_url = ${param_idx}")
                params.append(pull_request_url)
                param_idx += 1

            if pull_request_status is not None:
                updates.append(f"pull_request_status = ${param_idx}")
                params.append(pull_request_status)
                param_idx += 1

            if last_plan_output is not None:
                updates.append(f"last_plan_output = ${param_idx}")
                params.append(last_plan_output)
                param_idx += 1

            if last_plan_status is not None:
                updates.append(f"last_plan_status = ${param_idx}")
                params.append(last_plan_status)
                param_idx += 1

            if correction_attempts is not None:
                updates.append(f"correction_attempts = ${param_idx}")
                params.append(correction_attempts)
                param_idx += 1

            query = f"""
                UPDATE deployments
                SET {", ".join(updates)}
                WHERE id = $1
                RETURNING *
            """

            row = await conn.fetchrow(query, *params)
            return dict(row) if row else None

    async def get_by_pr_number(
        self,
        repo_full_name: str,
        pr_number: int,
    ) -> dict[str, Any] | None:
        """Get deployment by PR number (for Atlantis webhooks).

        Args:
            repo_full_name: GitHub repo full name (owner/repo)
            pr_number: Pull request number

        Returns:
            Deployment record or None
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                SELECT d.* FROM deployments d
                JOIN repositories r ON d.repository_id = r.id
                WHERE r.github_full_name = $1 AND d.pull_request_number = $2
                """,
                repo_full_name,
                pr_number,
            )
            return dict(row) if row else None

    async def increment_correction_attempts(
        self,
        deployment_id: UUID,
    ) -> int:
        """Increment the correction attempts counter.

        Args:
            deployment_id: Deployment ID

        Returns:
            New correction attempts count
        """
        async with get_db() as conn:
            result = await conn.fetchval(
                """
                UPDATE deployments
                SET correction_attempts = correction_attempts + 1,
                    updated_at = NOW()
                WHERE id = $1
                RETURNING correction_attempts
                """,
                deployment_id,
            )
            return int(result) if result else 0

    # =========================================================================
    # Security Scan Operations
    # =========================================================================

    async def update_security_scan(
        self,
        deployment_id: UUID,
        security_scan_status: str,
        security_issues_count: int | None = None,
    ) -> dict[str, Any] | None:
        """Update security scan status for a deployment.

        Args:
            deployment_id: Deployment ID
            security_scan_status: Scan status (passed, warning, error, unavailable)
            security_issues_count: Number of issues found (optional)

        Returns:
            Updated deployment or None
        """
        async with get_db() as conn:
            row = await conn.fetchrow(
                """
                UPDATE deployments
                SET security_scan_status = $2,
                    security_issues_count = $3,
                    updated_at = NOW()
                WHERE id = $1
                RETURNING *
                """,
                deployment_id,
                security_scan_status,
                security_issues_count,
            )
            return dict(row) if row else None


# Singleton instance
deployment_repository = DeploymentRepository()
