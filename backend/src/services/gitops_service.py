"""GitOps service for managing Terraform in user repositories.

T200 [GitOps] - Implements the "AI as Junior Engineer" model where generated
Terraform is committed to Git, reviewed via Pull Requests, and applied via
native FullRestore GitOps workflow.

Enhanced with:
- Security validation badges in PR body
- AI reasoning section
- Cost estimation table
"""

from __future__ import annotations

import base64
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from src.services.github_service import github_service

if TYPE_CHECKING:
    from src.services.security_pipeline import ValidationPipelineResult

logger = logging.getLogger(__name__)
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str | None) -> str:
    """Strip ANSI escape sequences from CLI output for GitHub comments."""
    if not text:
        return ""
    return _ANSI_ESCAPE_RE.sub("", text)


@dataclass
class GitOpsDeployment:
    """Represents a GitOps-managed deployment."""

    deployment_id: str
    repo_full_name: str
    branch_name: str
    pull_request_number: int | None
    pull_request_url: str | None
    terraform_path: str
    status: str  # "pending_pr", "pending_review", "approved", "applying", "applied", "failed"


class GitOpsService:
    """Manages GitOps workflow for deployments."""

    TERRAFORM_DIR = "terraform/fullrestore"
    BRANCH_PREFIX = "fullrestore/deploy"

    async def create_deployment_pr(
        self,
        deployment_id: str,
        repo_full_name: str,
        terraform_files: dict[str, str],
        deployment_name: str,
        access_token: str,
        base_branch: str = "main",
        validation_result: ValidationPipelineResult | None = None,
        terraform_reasoning: str | None = None,
        estimated_cost: dict[str, float] | None = None,
    ) -> GitOpsDeployment:
        """Create a PR with generated Terraform files.

        This method is idempotent - if a branch/PR already exists from a previous
        retry attempt, it will be reused instead of creating duplicates.

        Args:
            deployment_id: Unique deployment identifier
            repo_full_name: "owner/repo"
            terraform_files: Dict of filename -> content
            deployment_name: Human-readable deployment name
            access_token: GitHub OAuth token
            base_branch: Target branch for PR
            validation_result: Optional validation pipeline result for badges
            terraform_reasoning: Optional AI reasoning explanation
            estimated_cost: Optional cost breakdown by resource

        Returns:
            GitOpsDeployment with PR details
        """
        # Generate unique branch name (deterministic based on deployment_id)
        short_id = deployment_id[:8]
        branch_name = f"{self.BRANCH_PREFIX}-{short_id}"

        # Check if branch already exists (idempotent retry support)
        branch_exists = await github_service.branch_exists(
            repo_full_name=repo_full_name,
            branch_name=branch_name,
            access_token=access_token,
        )

        if not branch_exists:
            # Create branch
            logger.info(f"Creating branch {branch_name} from {base_branch}")
            await github_service.create_branch(
                repo_full_name=repo_full_name,
                branch_name=branch_name,
                from_branch=base_branch,
                access_token=access_token,
            )
        else:
            logger.info(f"Branch {branch_name} already exists, reusing for retry")

        # Commit Terraform files (skip if content unchanged to avoid duplicate commits)
        terraform_path = f"{self.TERRAFORM_DIR}/{deployment_id}"
        for filename, content in terraform_files.items():
            file_path = f"{terraform_path}/{filename}"

            # Check if file already exists with same content (idempotent retry support)
            sha = None
            if branch_exists:
                try:
                    existing = await github_service.get_file_content_with_sha(
                        repo_full_name=repo_full_name,
                        file_path=file_path,
                        branch=branch_name,
                        access_token=access_token,
                    )
                    sha = existing.get("sha")

                    # Decode existing content and compare
                    existing_content = base64.b64decode(existing.get("content", "")).decode("utf-8")
                    if existing_content == content:
                        logger.info(f"File {file_path} unchanged, skipping commit")
                        continue  # Skip this file, content is identical
                except Exception:
                    pass  # File doesn't exist yet on this branch

            logger.info(f"Creating/updating file {file_path}")
            await github_service.create_or_update_file(
                repo_full_name=repo_full_name,
                file_path=file_path,
                content=content,
                message=f"[FullRestore] Add {filename} for {deployment_name}",
                branch=branch_name,
                access_token=access_token,
                sha=sha,
            )

        # Check for existing PR before creating (idempotent retry support)
        existing_prs = await github_service.list_pull_requests(
            repo_full_name=repo_full_name,
            head=branch_name,
            state="open",
            access_token=access_token,
        )

        if existing_prs:
            # Reuse existing PR
            pr = existing_prs[0]
            logger.info(f"PR #{pr['number']} already exists for branch {branch_name}, reusing")
            return GitOpsDeployment(
                deployment_id=deployment_id,
                repo_full_name=repo_full_name,
                branch_name=branch_name,
                pull_request_number=pr["number"],
                pull_request_url=pr["html_url"],
                terraform_path=terraform_path,
                status="pending_review",
            )

        # Create PR
        pr_title = f"[FullRestore] Deploy {deployment_name}"
        pr_body = self._generate_pr_body(
            deployment_id=deployment_id,
            deployment_name=deployment_name,
            terraform_files=terraform_files,
            validation_result=validation_result,
            reasoning=terraform_reasoning,
            estimated_cost=estimated_cost,
        )

        logger.info(f"Creating PR: {pr_title}")
        pr = await github_service.create_pull_request(
            repo_full_name=repo_full_name,
            title=pr_title,
            body=pr_body,
            head=branch_name,
            base=base_branch,
            access_token=access_token,
        )

        return GitOpsDeployment(
            deployment_id=deployment_id,
            repo_full_name=repo_full_name,
            branch_name=branch_name,
            pull_request_number=pr["number"],
            pull_request_url=pr["html_url"],
            terraform_path=terraform_path,
            status="pending_review",
        )

    async def approve_and_merge(
        self,
        repo_full_name: str,
        pull_number: int,
        access_token: str,
    ) -> dict:
        """Approve and merge a deployment PR.

        This triggers Atlantis to run `terraform apply`.
        """
        result = await github_service.merge_pull_request(
            repo_full_name=repo_full_name,
            pull_number=pull_number,
            commit_title=f"[FullRestore] Apply deployment #{pull_number}",
            merge_method="squash",
            access_token=access_token,
        )
        return result

    async def close_deployment_pr(
        self,
        repo_full_name: str,
        pull_number: int,
        access_token: str,
    ) -> None:
        """Close a deployment PR (e.g. on cleanup/cancellation)."""
        await github_service.update_pull_request(
            repo_full_name=repo_full_name,
            pull_number=pull_number,
            state="closed",
            access_token=access_token,
        )

    async def push_fix_commit(
        self,
        repo_full_name: str,
        branch_name: str,
        terraform_files: dict[str, str],
        fix_description: str,
        access_token: str,
    ) -> None:
        """Push a fix commit to an existing PR branch.

        Used by the self-correcting AI loop when plan fails.
        """
        for filename, content in terraform_files.items():
            # Get existing file SHA
            sha = None
            try:
                existing = await github_service.get_file_content_with_sha(
                    repo_full_name=repo_full_name,
                    file_path=filename,
                    branch=branch_name,
                    access_token=access_token,
                )
                sha = existing.get("sha")
            except Exception:
                pass  # File doesn't exist, will create

            await github_service.create_or_update_file(
                repo_full_name=repo_full_name,
                file_path=filename,
                content=content,
                message=f"[FullRestore] Fix: {fix_description}",
                branch=branch_name,
                access_token=access_token,
                sha=sha,
            )

    async def get_pr_details(
        self,
        repo_full_name: str,
        pull_number: int,
        access_token: str,
    ) -> dict:
        """Get full PR details including files and comments."""
        pr = await github_service.get_pull_request(
            repo_full_name=repo_full_name,
            pull_number=pull_number,
            access_token=access_token,
        )
        files = await github_service.get_pull_request_files(
            repo_full_name=repo_full_name,
            pull_number=pull_number,
            access_token=access_token,
        )
        comments = await github_service.get_pull_request_comments(
            repo_full_name=repo_full_name,
            pull_number=pull_number,
            access_token=access_token,
        )

        return {
            "pr": pr,
            "files": files,
            "comments": comments,
        }

    def _generate_pr_body(
        self,
        deployment_id: str,
        deployment_name: str,
        terraform_files: dict[str, str],
        validation_result: ValidationPipelineResult | None = None,
        reasoning: str | None = None,
        estimated_cost: dict[str, float] | None = None,
    ) -> str:
        """Generate enhanced PR description with deployment details.

        Includes:
        - Security validation badges
        - AI reasoning section
        - Cost estimation table
        - File list
        - Usage instructions
        """
        lines: list[str] = []

        # Header
        timestamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        lines.append("## FullRestore Deployment\n")
        lines.append(f"**Deployment ID:** `{deployment_id}`")
        lines.append(f"**Name:** {deployment_name}")
        lines.append(f"**Generated:** {timestamp}\n")

        # Security validation section
        lines.append("### Security Validation\n")
        if validation_result:
            lines.append(validation_result.to_pr_summary())
        else:
            lines.append("![Security](https://img.shields.io/badge/security-pending-gray)")
            lines.append("\n*Security scan will run on PR creation.*")

        # AI reasoning section
        if reasoning:
            lines.append("\n### AI Reasoning\n")
            # Quote the reasoning text
            reasoning_lines = reasoning.strip().split("\n")
            for line in reasoning_lines:
                lines.append(f"> {line}")

        # Cost estimation section
        if estimated_cost:
            lines.append("\n### Estimated Monthly Cost\n")
            total = sum(estimated_cost.values())
            lines.append(f"**Total:** ${total:.2f}/month\n")
            lines.append("| Resource | Cost |")
            lines.append("|----------|------|")
            for resource, cost in estimated_cost.items():
                if resource != "total":  # Skip if total is in the dict
                    lines.append(f"| {resource} | ${cost:.2f} |")

        # Files changed section
        lines.append("\n### Files Changed\n")
        terraform_path = f"{self.TERRAFORM_DIR}/{deployment_id}"
        for filename in terraform_files:
            lines.append(f"- `{terraform_path}/{filename}`")

        # What will happen section
        lines.append("\n### What Will Happen\n")
        lines.append("1. FullRestore will automatically run `terraform plan` and comment with the changes")
        lines.append("2. Review the plan output below")
        lines.append("3. If satisfied, approve and merge this PR to apply the changes")
        lines.append("4. FullRestore will run `terraform apply` on merge")

        # Commands section
        lines.append("\n### Commands\n")
        lines.append("- Comment `fullrestore plan` to re-run the plan")
        lines.append("- Comment `fullrestore apply` to apply without merging (not recommended)")

        # Footer
        lines.append("\n---")
        lines.append("*Generated by [FullRestore](https://fullrestore.dev) - AI-powered infrastructure deployment*")

        return "\n".join(lines)

    def format_plan_comment(
        self,
        deployment_id: str,
        plan_output: str,
        changes: dict[str, int],
        success: bool,
        error_message: str | None = None,
    ) -> str:
        """Format Terraform plan output as a PR comment.

        Args:
            deployment_id: Unique deployment identifier
            plan_output: Raw terraform plan output
            changes: Dict with 'add', 'change', 'destroy' counts
            success: Whether the plan succeeded
            error_message: Error message if plan failed

        Returns:
            Formatted Markdown comment body
        """
        if success:
            status_emoji = "✅"
            status_text = "Plan Succeeded"
        else:
            status_emoji = "❌"
            status_text = "Plan Failed"

        add_count = changes.get("add", 0)
        change_count = changes.get("change", 0)
        destroy_count = changes.get("destroy", 0)

        # Clean ANSI escape codes and truncate for GitHub comment limit (65535 chars)
        plan_output = _strip_ansi(plan_output)
        error_message = _strip_ansi(error_message)

        max_output_len = 50000
        truncated = len(plan_output) > max_output_len
        display_output = plan_output[:max_output_len] if truncated else plan_output
        truncation_note = "\n\n*Output truncated. See logs for full output.*" if truncated else ""

        comment = f"""## {status_emoji} {status_text}

**Deployment:** `{deployment_id}`

| Add | Change | Destroy |
|:---:|:------:|:-------:|
| {add_count} | {change_count} | {destroy_count} |

"""

        if error_message:
            comment += f"""### Error

```
{error_message}
```

"""

        comment += f"""<details>
<summary>Show Plan Output</summary>

```hcl
{display_output}{truncation_note}
```

</details>

---
"""

        if success:
            comment += "*To apply: Approve and merge this PR, or comment `fullrestore apply`*"
        else:
            comment += "*Fix the errors and push changes, or comment `fullrestore plan` to re-run*"

        return comment

    async def post_plan_result(
        self,
        repo_full_name: str,
        pr_number: int,
        deployment_id: str,
        plan_output: str,
        changes: dict[str, int],
        success: bool,
        access_token: str,
        error_message: str | None = None,
    ) -> dict:
        """Post plan result as a comment on the PR.

        Args:
            repo_full_name: Repository in format 'owner/repo'
            pr_number: Pull request number
            deployment_id: Unique deployment identifier
            plan_output: Raw terraform plan output
            changes: Dict with 'add', 'change', 'destroy' counts
            success: Whether the plan succeeded
            access_token: GitHub access token
            error_message: Error message if plan failed

        Returns:
            Created comment data from GitHub API
        """
        comment_body = self.format_plan_comment(
            deployment_id=deployment_id,
            plan_output=plan_output,
            changes=changes,
            success=success,
            error_message=error_message,
        )

        return await github_service.create_issue_comment(
            repo_full_name=repo_full_name,
            issue_number=pr_number,
            body=comment_body,
            access_token=access_token,
        )

    async def post_security_scan_result(
        self,
        repo_full_name: str,
        pr_number: int,
        deployment_id: str,
        security_result,  # SecurityPipelineResult
        access_token: str,
    ) -> None:
        """Post security scan results as a PR comment.

        Args:
            repo_full_name: Repository in format 'owner/repo'
            pr_number: Pull request number
            deployment_id: Deployment identifier
            security_result: SecurityPipelineResult from security pipeline
            access_token: GitHub access token
        """
        # Build comment body
        if security_result.passed:
            status_emoji = "\u2705"  # checkmark
            status_text = "All security checks passed"
        else:
            status_emoji = "\u26a0\ufe0f"  # warning
            status_text = "Security issues detected"

        comment_body = f"""## {status_emoji} Security Scan Results

**Deployment:** `{deployment_id}`
**Status:** {status_text}

"""

        # Add checkov results
        if security_result.checkov_result:
            issues = security_result.checkov_result.failed_checks
            if issues:
                comment_body += f"""### IaC Security (Checkov)

Found {len(issues)} issue(s):

| Check | Resource | File |
|-------|----------|------|
"""
                for check in issues[:10]:  # Limit to 10
                    check_id = check.get("check_id", "N/A")
                    resource = check.get("resource", "N/A")
                    file_path = check.get("file_path", "N/A")
                    comment_body += f"| {check_id} | {resource} | {file_path} |\n"

                if len(issues) > 10:
                    comment_body += f"\n*...and {len(issues) - 10} more*\n"
            else:
                comment_body += "### IaC Security (Checkov)\n\u2705 No issues found\n"

        # Add OPA results
        if security_result.opa_result:
            violations = security_result.opa_result.violations
            if violations:
                comment_body += f"""\n### Policy Violations (OPA)

Found {len(violations)} violation(s):

"""
                for v in violations[:5]:
                    msg = v.get("message", str(v)) if isinstance(v, dict) else str(v)
                    comment_body += f"- {msg}\n"
            else:
                comment_body += "\n### Policy Violations (OPA)\n\u2705 No violations found\n"

        comment_body += """
---
*Security scans by [FullRestore](https://fullrestore.dev) - these are advisory and do not block deployment*
"""

        await github_service.create_issue_comment(
            repo_full_name=repo_full_name,
            issue_number=pr_number,
            body=comment_body,
            access_token=access_token,
        )


gitops_service = GitOpsService()
