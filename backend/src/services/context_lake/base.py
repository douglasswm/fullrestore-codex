"""Context Lake base interfaces and aggregation logic.

The ContextLake class aggregates all context needed for AI-assisted
Terraform generation, replacing the DeploymentIntent model.
"""

from __future__ import annotations

import asyncio
from datetime import datetime  # noqa: TC003 - required at runtime for Pydantic model
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from .deployment_history import DeploymentHistoryProvider
    from .provider_schemas import ProviderSchemaFetcher
    from .repository_context import RepositoryContextProvider
    from .security_policies import SecurityPolicyProvider


class DetectedEnvVar(BaseModel):
    """Environment variable detected from repository analysis."""

    name: str = Field(..., description="Variable name (e.g., DATABASE_URL)")
    source: str = Field(..., description="Source file: dockerfile, package.json, .env.example")
    is_secret: bool = Field(default=False, description="Whether this is a secret value")
    default_value: str | None = Field(default=None, description="Default value if known")


class DeploymentHistoryEntry(BaseModel):
    """Historical deployment record for context."""

    deployment_id: str = Field(..., description="Unique deployment identifier")
    provider: str = Field(..., description="Cloud provider (digitalocean, aws, etc.)")
    project_type: str = Field(..., description="Detected project type")
    terraform_config: dict[str, Any] = Field(
        default_factory=dict,
        description="Terraform configuration that was used",
    )
    success: bool = Field(..., description="Whether deployment succeeded")
    created_at: datetime = Field(..., description="When deployment was created")


class SecurityPolicy(BaseModel):
    """Security policy for an organization."""

    name: str = Field(..., description="Policy name")
    policy_type: str = Field(
        ...,
        description="Policy type: checkov_skip, required_tags, blocked_resources",
    )
    policy_json: dict[str, Any] = Field(
        default_factory=dict,
        description="Policy configuration as JSON",
    )
    enabled: bool = Field(default=True, description="Whether policy is active")


class ContextLakeResult(BaseModel):
    """Complete context for Terraform generation.

    This is the input to the Terraform Generation Agent, containing all
    context needed to generate valid, secure Terraform configurations.
    """

    # Provider context
    provider: str = Field(..., description="Cloud provider (digitalocean, aws, etc.)")
    provider_version: str = Field(..., description="Provider version being used")
    provider_schema: dict[str, Any] = Field(
        default_factory=dict,
        description="Full provider schema from OpenTofu Registry",
    )
    available_resources: list[str] = Field(
        default_factory=list,
        description="List of available resource types (e.g., digitalocean_droplet)",
    )

    # Repository context
    repository_url: str = Field(..., description="Full repository URL")
    branch: str = Field(default="main", description="Git branch being deployed")
    repository_analysis: dict[str, Any] = Field(
        default_factory=dict,
        description="Serialized AnalysisResult from repository scan",
    )
    detected_services: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Services detected in the repository",
    )
    environment_variables: list[DetectedEnvVar] = Field(
        default_factory=list,
        description="Environment variables detected",
    )

    # Historical context
    deployment_history: list[DeploymentHistoryEntry] = Field(
        default_factory=list,
        description="Recent deployment history for this user",
    )
    successful_patterns: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Terraform configs from successful deployments",
    )

    # Security policies
    security_policies: list[SecurityPolicy] = Field(
        default_factory=list,
        description="Organization security policies",
    )
    required_tags: dict[str, str] = Field(
        default_factory=dict,
        description="Tags that must be applied to all resources",
    )
    blocked_resources: list[str] = Field(
        default_factory=list,
        description="Resource types that are blocked by policy",
    )

    def to_prompt_context(self) -> str:
        """Format context for LLM system prompt.

        Returns a structured text format that can be injected into
        the Terraform Generation Agent's system prompt.
        """
        sections = []

        # Provider section
        sections.append(f"## Provider: {self.provider} (v{self.provider_version})")
        sections.append(f"Available resources: {len(self.available_resources)}")
        if self.available_resources:
            # Show first 20 resources as examples
            sample = self.available_resources[:20]
            sections.append(f"Key resources: {', '.join(sample)}")
            if len(self.available_resources) > 20:
                sections.append(f"  ... and {len(self.available_resources) - 20} more")

        # Repository section
        sections.append("\n## Repository Analysis")
        sections.append(f"URL: {self.repository_url}")
        sections.append(f"Branch: {self.branch}")
        if self.detected_services:
            sections.append(f"Services detected: {len(self.detected_services)}")
            for svc in self.detected_services:
                name = svc.get("name", "unknown")
                project_type = svc.get("project_type", "unknown")
                sections.append(f"  - {name}: {project_type}")

        # Environment variables
        if self.environment_variables:
            sections.append(f"\n## Environment Variables ({len(self.environment_variables)} detected)")
            for env in self.environment_variables:
                secret_marker = " [SECRET]" if env.is_secret else ""
                sections.append(f"  - {env.name}{secret_marker} (from {env.source})")

        # Security policies
        if self.security_policies:
            sections.append(f"\n## Security Policies ({len(self.security_policies)} active)")
            for policy in self.security_policies:
                sections.append(f"  - {policy.name}: {policy.policy_type}")

        # Blocked resources (important for LLM to know)
        if self.blocked_resources:
            sections.append("\n## Blocked Resources (DO NOT USE)")
            for res in self.blocked_resources:
                sections.append(f"  - {res}")

        # Required tags
        if self.required_tags:
            sections.append("\n## Required Tags (MUST apply to all resources)")
            for key, value in self.required_tags.items():
                sections.append(f"  - {key}: {value}")

        # Historical patterns (if any)
        if self.successful_patterns:
            sections.append(f"\n## Successful Patterns ({len(self.successful_patterns)} recent)")
            sections.append("  (Use these as reference for similar deployments)")

        return "\n".join(sections)


class ContextLake:
    """Central context aggregator for Terraform generation.

    The ContextLake fetches and aggregates context from multiple sources:
    - Provider schemas from OpenTofu Registry (with caching)
    - Repository analysis from AnalysisService
    - Deployment history from HistoryService
    - Security policies from database

    Usage:
        lake = ContextLake(
            schema_fetcher=schema_fetcher,
            repo_provider=repo_provider,
            history_provider=history_provider,
            policy_provider=policy_provider,
        )

        context = await lake.build_context(
            provider="digitalocean",
            repo_full_name="owner/repo",
            branch="main",
            access_token=token,
            user_id=user_id,
        )

        # Pass context to Terraform Generation Agent
        prompt_context = context.to_prompt_context()
    """

    def __init__(
        self,
        schema_fetcher: ProviderSchemaFetcher,
        repo_provider: RepositoryContextProvider,
        history_provider: DeploymentHistoryProvider,
        policy_provider: SecurityPolicyProvider,
    ) -> None:
        """Initialize Context Lake with all providers.

        Args:
            schema_fetcher: Fetches provider schemas from OpenTofu Registry
            repo_provider: Provides repository analysis context
            history_provider: Provides deployment history context
            policy_provider: Provides security policy context
        """
        self.schema_fetcher = schema_fetcher
        self.repo_provider = repo_provider
        self.history_provider = history_provider
        self.policy_provider = policy_provider

    async def build_context(
        self,
        provider: str,
        repo_full_name: str,
        branch: str,
        access_token: str,
        user_id: str,
        organization_id: str | None = None,
    ) -> ContextLakeResult:
        """Aggregate all context needed for Terraform generation.

        Fetches context from all providers in parallel for performance.

        Args:
            provider: Cloud provider (e.g., "digitalocean")
            repo_full_name: GitHub repo (owner/name format)
            branch: Git branch to analyze
            access_token: GitHub access token
            user_id: User ID for history lookup
            organization_id: Optional org ID for policy lookup

        Returns:
            ContextLakeResult with all aggregated context
        """
        # Fetch all context in parallel for performance
        schema_task = self.schema_fetcher.get_provider_schema(provider)
        repo_task = self.repo_provider.get_context(repo_full_name, branch, access_token)
        history_task = self.history_provider.get_history(user_id, provider)
        policy_task = self.policy_provider.get_policies(organization_id)

        schema, repo_ctx, history, policies = await asyncio.gather(schema_task, repo_task, history_task, policy_task)

        # Extract blocked resources and required tags from policies
        blocked_resources: list[str] = []
        required_tags: dict[str, str] = {}

        for policy in policies:
            if policy.policy_type == "blocked_resources":
                blocked_resources.extend(policy.policy_json.get("resources", []))
            elif policy.policy_type == "required_tags":
                required_tags.update(policy.policy_json.get("tags", {}))

        # Find successful patterns from history (last 5 successes)
        successful = [h for h in history if h.success]
        patterns = [h.terraform_config for h in successful[:5]]

        # Serialize detected services for context
        services_data = [svc.model_dump() if hasattr(svc, "model_dump") else dict(svc) for svc in repo_ctx.services]

        return ContextLakeResult(
            # Provider context
            provider=provider,
            provider_version=schema.version,
            provider_schema=schema.model_dump() if hasattr(schema, "model_dump") else {},
            available_resources=list(schema.resources.keys()) if hasattr(schema, "resources") else [],
            # Repository context
            repository_url=f"https://github.com/{repo_full_name}",
            branch=branch,
            repository_analysis=(
                repo_ctx.analysis.model_dump() if repo_ctx.analysis and hasattr(repo_ctx.analysis, "model_dump") else {}
            ),
            detected_services=services_data,
            environment_variables=repo_ctx.env_vars,
            # Historical context
            deployment_history=history,
            successful_patterns=patterns,
            # Security policies
            security_policies=policies,
            required_tags=required_tags,
            blocked_resources=blocked_resources,
        )
