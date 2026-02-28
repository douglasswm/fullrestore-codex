"""Audit service for generating compliance reports from Git history.

T210 [GitOps Phase 7] - Generate compliance reports from Git history.
"""

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.services.github_service import github_service

logger = logging.getLogger(__name__)


@dataclass
class AuditEntry:
    """Single audit log entry."""

    timestamp: datetime
    action: str  # "created", "modified", "deployed", "destroyed"
    actor: str  # GitHub username
    resource_type: str
    resource_name: str
    commit_sha: str
    pr_number: int | None
    details: dict[str, Any]


@dataclass
class ComplianceReport:
    """Compliance report for a time period."""

    generated_at: datetime
    period_start: datetime
    period_end: datetime
    entries: list[AuditEntry]
    summary: dict[str, int]


class AuditService:
    """Generates audit trails and compliance reports from Git history."""

    TERRAFORM_PATH = "terraform/fullrestore"

    async def get_deployment_audit_trail(
        self,
        repo_full_name: str,
        deployment_id: str,
        access_token: str,
    ) -> list[AuditEntry]:
        """Get full audit trail for a deployment from Git history.

        Args:
            repo_full_name: "owner/repo"
            deployment_id: Deployment ID
            access_token: GitHub access token

        Returns:
            List of audit entries for this deployment
        """
        terraform_path = f"{self.TERRAFORM_PATH}/{deployment_id}"

        try:
            commits = await github_service.get_commits_for_path(
                repo_full_name=repo_full_name,
                path=terraform_path,
                access_token=access_token,
            )
        except Exception as e:
            logger.warning(f"Failed to fetch commits for {terraform_path}: {e}")
            return []

        entries = []
        for commit in commits:
            commit_data = commit.get("commit", {})
            author = commit_data.get("author", {})

            timestamp_str = author.get("date", "")
            try:
                timestamp = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            except ValueError:
                timestamp = datetime.utcnow()

            entry = AuditEntry(
                timestamp=timestamp,
                action=self._determine_action(commit_data.get("message", "")),
                actor=author.get("name", "Unknown"),
                resource_type="terraform",
                resource_name=deployment_id,
                commit_sha=commit.get("sha", ""),
                pr_number=self._extract_pr_number(commit),
                details={
                    "message": commit_data.get("message", ""),
                    "files_changed": len(commit.get("files", [])),
                },
            )
            entries.append(entry)

        return entries

    async def generate_compliance_report(
        self,
        repo_full_name: str,
        start_date: datetime,
        end_date: datetime,
        access_token: str,
    ) -> ComplianceReport:
        """Generate a compliance report for a time period.

        Args:
            repo_full_name: "owner/repo"
            start_date: Report start date
            end_date: Report end date
            access_token: GitHub access token

        Returns:
            Compliance report with entries and summary
        """
        try:
            commits = await github_service.get_commits_for_path(
                repo_full_name=repo_full_name,
                path=self.TERRAFORM_PATH,
                since=start_date.isoformat(),
                until=end_date.isoformat(),
                access_token=access_token,
            )
        except Exception as e:
            logger.warning(f"Failed to fetch commits: {e}")
            commits = []

        entries = []
        for commit in commits:
            commit_data = commit.get("commit", {})
            author = commit_data.get("author", {})

            timestamp_str = author.get("date", "")
            try:
                timestamp = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            except ValueError:
                timestamp = datetime.utcnow()

            entry = AuditEntry(
                timestamp=timestamp,
                action=self._determine_action(commit_data.get("message", "")),
                actor=author.get("name", "Unknown"),
                resource_type="terraform",
                resource_name=self._extract_deployment_id(commit),
                commit_sha=commit.get("sha", ""),
                pr_number=self._extract_pr_number(commit),
                details={"message": commit_data.get("message", "")},
            )
            entries.append(entry)

        # Generate summary
        summary = {
            "total_changes": len(entries),
            "deployments_created": sum(1 for e in entries if e.action == "created"),
            "deployments_modified": sum(1 for e in entries if e.action == "modified"),
            "deployments_deployed": sum(1 for e in entries if e.action == "deployed"),
            "deployments_destroyed": sum(1 for e in entries if e.action == "destroyed"),
            "unique_actors": len({e.actor for e in entries}),
        }

        return ComplianceReport(
            generated_at=datetime.utcnow(),
            period_start=start_date,
            period_end=end_date,
            entries=entries,
            summary=summary,
        )

    def _determine_action(self, commit_message: str) -> str:
        """Determine action from commit message.

        Args:
            commit_message: Git commit message

        Returns:
            Action string: created, modified, deployed, or destroyed
        """
        message_lower = commit_message.lower()
        if "destroy" in message_lower or "teardown" in message_lower:
            return "destroyed"
        if "add" in message_lower or "create" in message_lower:
            return "created"
        if "apply" in message_lower or "deploy" in message_lower:
            return "deployed"
        return "modified"

    def _extract_pr_number(self, commit: dict[str, Any]) -> int | None:
        """Extract PR number from commit if it was part of a PR.

        Args:
            commit: GitHub commit object

        Returns:
            PR number or None
        """
        # GitHub sometimes includes PR info in commit API response
        prs = commit.get("associated_pull_requests", [])
        if prs:
            return prs[0].get("number")

        # Try to extract from commit message (e.g., "Merge PR #123")
        message = commit.get("commit", {}).get("message", "")
        match = re.search(r"#(\d+)", message)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                pass

        return None

    def _extract_deployment_id(self, commit: dict[str, Any]) -> str:
        """Extract deployment ID from commit path.

        Args:
            commit: GitHub commit object

        Returns:
            Deployment ID or "unknown"
        """
        files = commit.get("files", [])
        for f in files:
            filename = f.get("filename", "")
            if filename.startswith(f"{self.TERRAFORM_PATH}/"):
                parts = filename.split("/")
                if len(parts) >= 3:
                    return parts[2]
        return "unknown"


# Singleton instance
audit_service = AuditService()
