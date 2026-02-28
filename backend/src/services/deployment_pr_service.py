"""Shared GitOps PR review/approval logic for deployments."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from uuid import UUID

from src.config.database import get_db
from src.models.deployment import DeploymentStatus, PullRequestStatus
from src.repositories.deployment_repository import deployment_repository
from src.services.deployment_service import deployment_service
from src.services.github_service import github_service
from src.services.gitops_service import gitops_service
from src.services.security.scrubber import SecretScrubber

logger = logging.getLogger(__name__)


def _has_write_permission(permission: str | None) -> bool:
    """Check whether a GitHub App permission level allows writes."""
    return permission in {"write", "admin"}


@dataclass
class DeploymentPRError(Exception):
    """Typed error for shared PR operations."""

    code: str
    message: str


class DeploymentPRService:
    """Shared service for GitOps PR retrieval and approval."""

    async def get_pr_review(
        self,
        deployment_id: str,
        user_uuid: UUID,
        github_username: str | None,
    ) -> dict:
        deployment = await deployment_service.get_deployment(deployment_id)
        if not deployment:
            raise DeploymentPRError("not_found", "Deployment not found")
        if deployment.user_id != user_uuid:
            raise DeploymentPRError("forbidden", "Access denied")

        db_deployment = await deployment_repository.get_by_id(UUID(deployment_id))
        if not db_deployment or not db_deployment.get("use_gitops"):
            raise DeploymentPRError("bad_request", "Not a GitOps deployment")

        pr_number = db_deployment.get("pull_request_number")
        if not pr_number:
            raise DeploymentPRError("bad_request", "No PR associated with this deployment")

        repo_full_name = await self._get_repo_full_name(deployment.repository_id)
        installation = await self._get_repo_installation(
            repo_full_name=repo_full_name,
            github_username=github_username,
            require_pr_write=False,
        )
        access_token = await github_service.get_installation_access_token(installation["id"])

        pr_details = await gitops_service.get_pr_details(
            repo_full_name=repo_full_name,
            pull_number=pr_number,
            access_token=access_token,
        )

        files = [
            {
                "filename": file_data["filename"],
                "status": file_data["status"],
                "additions": file_data["additions"],
                "deletions": file_data["deletions"],
                "patch": file_data.get("patch"),
            }
            for file_data in pr_details["files"]
        ]

        plan_output = None
        last_plan = db_deployment.get("last_plan_output")
        if last_plan:
            plan_output = self.parse_plan_output(last_plan)

        return {
            "pr_number": pr_number,
            "pr_url": db_deployment.get("pull_request_url", ""),
            "pr_title": pr_details["pr"]["title"],
            "pr_status": pr_details["pr"]["state"],
            "files": files,
            "plan_output": plan_output,
        }

    async def approve_and_merge_pr(
        self,
        deployment_id: str,
        user_uuid: UUID,
        github_username: str | None,
        actor_user_id: str | None = None,
    ) -> dict:
        deployment = await deployment_service.get_deployment(deployment_id)
        if not deployment:
            raise DeploymentPRError("not_found", "Deployment not found")
        if deployment.user_id != user_uuid:
            raise DeploymentPRError("forbidden", "Access denied")

        db_deployment = await deployment_repository.get_by_id(UUID(deployment_id))
        if not db_deployment or not db_deployment.get("use_gitops"):
            raise DeploymentPRError("bad_request", "Not a GitOps deployment")

        pr_number = db_deployment.get("pull_request_number")
        if not pr_number:
            raise DeploymentPRError("bad_request", "No PR associated with this deployment")

        repo_full_name = await self._get_repo_full_name(deployment.repository_id)
        installation = await self._get_repo_installation(
            repo_full_name=repo_full_name,
            github_username=github_username,
            require_pr_write=True,
        )
        access_token = await github_service.get_installation_access_token(installation["id"])

        pr_details = await gitops_service.get_pr_details(
            repo_full_name=repo_full_name,
            pull_number=pr_number,
            access_token=access_token,
        )
        if pr_details.get("pr", {}).get("mergeable") is False:
            raise DeploymentPRError(
                "conflict",
                "PR is not mergeable (conflicts or checks failed). Please review on GitHub.",
            )

        try:
            result = await gitops_service.approve_and_merge(
                repo_full_name=repo_full_name,
                pull_number=pr_number,
                access_token=access_token,
            )
        except Exception as exc:
            raise DeploymentPRError(
                "internal",
                f"Failed to merge PR: {SecretScrubber.scrub(str(exc))}",
            ) from exc

        await deployment_service.update_gitops_fields(
            deployment_id=deployment_id,
            pull_request_status=PullRequestStatus.MERGED.value,
        )

        apply_queued = False
        try:
            from src.workers.deployment_worker import apply_deployment_task

            apply_deployment_task.delay(
                deployment_id=deployment_id,
                pr_number=pr_number,
                repo_full_name=repo_full_name,
                installation_id=installation["id"],
                user_id=str(deployment.user_id),
                provider=deployment.provider,
            )
            apply_queued = True
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.exception(
                "Failed to enqueue apply task after PR merge; falling back to webhook trigger",
                extra={
                    "deployment_id": deployment_id,
                    "pr_number": pr_number,
                    "repo_full_name": repo_full_name,
                    "error": SecretScrubber.scrub(str(exc)),
                },
            )

        if apply_queued:
            await deployment_service.update_deployment_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.DEPLOYING,
            )

        message = (
            "PR merged successfully. Apply has been queued."
            if apply_queued
            else "PR merged successfully. Waiting for GitHub webhook to trigger apply."
        )

        return {
            "success": True,
            "merge_sha": result.get("sha"),
            "message": message,
            "deployment_id": deployment_id,
            "pr_number": pr_number,
            "actor_user_id": actor_user_id,
            "apply_queued": apply_queued,
        }

    async def _get_access_token_for_repo(self, repo_full_name: str, github_username: str | None) -> str:
        installation = await self._get_repo_installation(
            repo_full_name=repo_full_name,
            github_username=github_username,
            require_pr_write=True,
        )
        return await github_service.get_installation_access_token(installation["id"])

    async def _get_repo_installation(
        self,
        repo_full_name: str,
        github_username: str | None,
        require_pr_write: bool,
    ) -> dict:
        """Resolve GitHub App installation for a repository with permission checks."""
        if not github_username:
            raise DeploymentPRError("unauthorized", "GitHub authentication required")

        installation = await github_service.get_installation_for_repo(repo_full_name)
        if not installation:
            raise DeploymentPRError("forbidden", f"GitHub App is not installed for repository {repo_full_name}")

        if require_pr_write:
            permissions = installation.get("permissions", {}) if isinstance(installation, dict) else {}
            if not _has_write_permission(permissions.get("pull_requests")):
                raise DeploymentPRError(
                    "forbidden",
                    "GitHub App installation is missing required repository permission: pull_requests:write",
                )

        return installation

    async def _get_repo_full_name(self, repository_id: UUID | None) -> str:
        if not repository_id:
            raise DeploymentPRError("not_found", "Repository not found")
        async with get_db() as conn:
            repo_row = await conn.fetchrow(
                "SELECT github_full_name FROM repositories WHERE id = $1",
                repository_id,
            )
        if not repo_row:
            raise DeploymentPRError("not_found", "Repository not found")
        return repo_row["github_full_name"]

    @staticmethod
    def parse_plan_output(plan_text: str) -> dict[str, int | str]:
        """Parse Terraform plan output to extract resource counts."""
        add = 0
        change = 0
        destroy = 0

        match = re.search(
            r"Plan:\s*(\d+)\s*to add,\s*(\d+)\s*to change,\s*(\d+)\s*to destroy",
            plan_text,
        )
        if match:
            add = int(match.group(1))
            change = int(match.group(2))
            destroy = int(match.group(3))

        return {
            "add": add,
            "change": change,
            "destroy": destroy,
            "raw": plan_text,
        }


deployment_pr_service = DeploymentPRService()
