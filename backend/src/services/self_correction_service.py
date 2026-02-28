"""Self-correcting AI service for handling Terraform plan failures.

T200 [GitOps Phase 6] - Automatically analyzes plan failures and attempts to
generate fixes, pushing corrections to the PR branch for re-planning.
T200 [Phase 3] - Uses Pydantic models per Constitutional requirement.
"""

import json
import logging
import re

from src.models.plan_correction import (
    ErrorCategory,
    PlanCorrectionResult,
    is_auto_fixable,
)
from src.services.gitops_service import gitops_service

logger = logging.getLogger(__name__)


class SelfCorrectionService:
    """Handles automatic correction of Terraform plan failures."""

    MAX_CORRECTION_ATTEMPTS = 3
    MAX_PLAN_OUTPUT_LENGTH = 10000  # 10KB max for AI input

    async def handle_plan_failure(
        self,
        deployment_id: str,
        plan_output: str,
        current_terraform: dict[str, str],
        repo_full_name: str,
        branch_name: str,
        access_token: str,
        attempt: int = 1,
    ) -> bool:
        """Analyze plan failure and attempt automatic correction.

        Args:
            deployment_id: Deployment ID
            plan_output: Terraform plan error output
            current_terraform: Current Terraform files (path -> content)
            repo_full_name: GitHub repo (owner/repo)
            branch_name: PR branch name
            access_token: GitHub access token
            attempt: Current attempt number

        Returns:
            True if correction was pushed, False if giving up
        """
        if attempt > self.MAX_CORRECTION_ATTEMPTS:
            logger.warning(
                f"Max correction attempts ({self.MAX_CORRECTION_ATTEMPTS}) reached for deployment {deployment_id}"
            )
            return False

        logger.info(
            f"Attempting self-correction for deployment {deployment_id} "
            f"(attempt {attempt}/{self.MAX_CORRECTION_ATTEMPTS})"
        )

        # Sanitize plan output before sending to AI (security)
        sanitized_output = self._sanitize_plan_output(plan_output)

        # Ask AI to analyze the failure and generate fix
        correction = await self.analyze_plan_failure(
            plan_output=sanitized_output,
            terraform_files=current_terraform,
        )

        # Check if fix is auto-applicable using Pydantic model validation
        if not is_auto_fixable(correction):
            logger.info(
                f"AI correction not auto-applicable: {correction.reason} "
                f"(category={correction.error_category}, confidence={correction.confidence})"
            )
            return False

        if not correction.fixed_terraform:
            logger.warning("AI said can_fix=True but provided no fixed Terraform")
            return False

        # Push the corrected Terraform
        await gitops_service.push_fix_commit(
            repo_full_name=repo_full_name,
            branch_name=branch_name,
            terraform_files=correction.fixed_terraform,
            fix_description=correction.fix_description or "Auto-fix by AI",
            access_token=access_token,
        )

        logger.info(
            f"Pushed correction commit: {correction.fix_description}",
            extra={
                "deployment_id": deployment_id,
                "attempt": attempt,
                "confidence": correction.confidence,
                "error_category": correction.error_category.value,
            },
        )

        return True

    def _sanitize_plan_output(self, plan_output: str) -> str:
        """Sanitize plan output before sending to AI.

        Removes potential prompt injection vectors and limits size.

        Args:
            plan_output: Raw Terraform plan output

        Returns:
            Sanitized output safe for AI processing
        """
        # Remove ANSI escape codes
        ansi_escape = re.compile(r"\x1b\[[0-9;]*m")
        sanitized = ansi_escape.sub("", plan_output)

        # Remove HTML-like tags that could be prompt injection
        sanitized = re.sub(r"<[^>]+>", "", sanitized)

        # Scrub common secret patterns
        secret_patterns = [
            (r'(?i)(api_key|apikey|secret|token|password)\s*[:=]\s*["\']?[^"\'\s]+["\']?', r"\1=***REDACTED***"),
            (r"ghp_[a-zA-Z0-9]{36}", "***GITHUB_TOKEN***"),
            (r"gho_[a-zA-Z0-9]{36}", "***GITHUB_OAUTH***"),
            (r"dop_v1_[a-zA-Z0-9]{64}", "***DO_TOKEN***"),
        ]

        for pattern, replacement in secret_patterns:
            sanitized = re.sub(pattern, replacement, sanitized)

        # Truncate to max length
        if len(sanitized) > self.MAX_PLAN_OUTPUT_LENGTH:
            sanitized = sanitized[: self.MAX_PLAN_OUTPUT_LENGTH] + "\n... (truncated)"

        return sanitized

    async def analyze_plan_failure(
        self,
        plan_output: str,
        terraform_files: dict[str, str],
    ) -> PlanCorrectionResult:
        """Analyze a Terraform plan failure and attempt to generate a fix.

        Common fixable issues:
        - Invalid resource names (resource_config)
        - Missing required attributes (missing_attribute)
        - Incorrect attribute types (type_mismatch)
        - Region/availability zone mismatches (region_mismatch)
        - Quota/limit violations (quota_limit)

        Non-fixable issues:
        - Authentication failures (provider_auth)
        - Permission denied (permission_denied)
        - External dependencies (external)

        Args:
            plan_output: Terraform plan error output (should be sanitized)
            terraform_files: Current Terraform files (path -> content)

        Returns:
            PlanCorrectionResult with analysis and potential fix
        """
        # Import here to avoid circular dependency between services
        from src.services.cognitive_service import cognitive_service

        # Format terraform files for the prompt
        tf_content = self._format_terraform_files(terraform_files)

        # Prompt with explicit error categories for structured output
        prompt = f"""Analyze this Terraform plan failure and determine if it can be automatically fixed.

PLAN OUTPUT:
```
{plan_output}
```

CURRENT TERRAFORM FILES:
{tf_content}

Classify the error into one of these categories:
- resource_config: Invalid resource configuration
- missing_attribute: Required attribute missing
- type_mismatch: Incorrect attribute type
- region_mismatch: Region/availability zone mismatch
- quota_limit: Quota exceeded (suggest smaller size)
- provider_auth: Authentication failures (NEVER auto-fix)
- permission_denied: Insufficient permissions (NEVER auto-fix)
- external: External dependency issues (NEVER auto-fix)
- network: Network connectivity issues
- unknown: Cannot classify

If the error can be fixed by modifying the Terraform code:
1. Provide a brief description of the fix
2. Provide the corrected Terraform files
3. Rate your confidence (0.0-1.0) in the fix being correct

Respond in JSON format:
{{
  "can_fix": true/false,
  "error_category": "category_name",
  "reason": "explanation",
  "fix_description": "what was fixed" (if can_fix),
  "fixed_files": {{"filename": "content"}} (if can_fix),
  "confidence": 0.0-1.0,
  "requires_user_input": true/false,
  "suggested_user_action": "what user should do" (if requires_user_input)
}}
"""

        try:
            response = await cognitive_service._call_claude(prompt)

            # Parse response - extract JSON from potential markdown code blocks
            json_str = self._extract_json(response)
            result = json.loads(json_str)

            # Map category string to enum
            category_str = result.get("error_category", "unknown").lower()
            try:
                error_category = ErrorCategory(category_str)
            except ValueError:
                error_category = ErrorCategory.UNKNOWN

            return PlanCorrectionResult(
                can_fix=result.get("can_fix", False),
                error_category=error_category,
                reason=result.get("reason", "Unknown"),
                fix_description=result.get("fix_description"),
                fixed_terraform=result.get("fixed_files"),
                confidence=float(result.get("confidence", 0.0)),
                requires_user_input=result.get("requires_user_input", False),
                suggested_user_action=result.get("suggested_user_action"),
            )

        except Exception as e:
            logger.error(f"Failed to analyze plan failure: {e}")
            return PlanCorrectionResult(
                can_fix=False,
                error_category=ErrorCategory.UNKNOWN,
                reason=f"Analysis failed: {e}",
                confidence=0.0,
            )

    @staticmethod
    def _extract_json(response: str) -> str:
        """Extract JSON string from a response that may be wrapped in markdown code blocks."""
        if "```json" in response:
            json_start = response.find("```json") + 7
            json_end = response.find("```", json_start)
            return response[json_start:json_end].strip()
        if "```" in response:
            json_start = response.find("```") + 3
            json_end = response.find("```", json_start)
            return response[json_start:json_end].strip()
        return response.strip()

    def _format_terraform_files(self, terraform_files: dict[str, str]) -> str:
        """Format terraform files for inclusion in prompt."""
        sections = []
        for filename, content in terraform_files.items():
            sections.append(f"### {filename}\n```hcl\n{content}\n```")
        return "\n\n".join(sections)


# Singleton instance
self_correction_service = SelfCorrectionService()
