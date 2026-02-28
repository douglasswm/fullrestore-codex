"""BAML-based cognitive service for type-safe LLM outputs.

This service provides an alternative to CognitiveService using BAML
for structured, type-safe outputs. Enabled via feature flag.

BAML Functions:
- GenerateDeploymentIntent: Generate deployment config from analysis
- ExtractEnvironmentVars: Extract env vars from code/config files
- ParseExistingInfrastructure: Parse Terraform/Docker infrastructure
- ValidateDeploymentSpec: Validate deployment configuration
- ValidateProviderCredentials: Validate cloud provider credentials
"""

import logging
import os
from typing import Any

from src.diagrams.ascii_renderer import ascii_renderer
from src.models.cloud_provider import CloudProvider, get_default_region
from src.models.deployment_intent import (
    DeploymentIntent,
    ResourceSpec,
    ScalingConfig,
    ScalingTier,
)
from src.services.analysis_service import AnalysisResult
from src.services.observability import traced
from src.services.security.scrubber import SecretScrubber

logger = logging.getLogger(__name__)

# Feature flag for BAML
_baml_enabled: bool | None = None


def is_baml_enabled() -> bool:
    """Check if BAML integration is enabled via feature flag.

    BAML is enabled by default for type-safe LLM outputs.
    Set FEATURE_FLAG_BAML_COGNITIVE=false to disable.
    """
    global _baml_enabled
    if _baml_enabled is None:
        _baml_enabled = os.getenv("FEATURE_FLAG_BAML_COGNITIVE", "true").lower() == "true"
    return _baml_enabled


class BAMLCognitiveServiceError(Exception):
    """Error from BAML cognitive service."""


class BAMLCognitiveService:
    """BAML-based cognitive service for type-safe intent generation."""

    def __init__(self) -> None:
        self._baml_client: Any = None

    def _get_baml_client(self) -> tuple[Any, Any]:
        """Lazy-load BAML client and types.

        Returns:
            Tuple of (baml client, baml types module)
        """
        if self._baml_client is None:
            try:
                from src import baml_client
                from src.baml_client import types as baml_types

                self._baml_client = (baml_client.b, baml_types)
            except (ImportError, AttributeError) as e:
                raise BAMLCognitiveServiceError(f"BAML client not generated. Run 'baml-cli generate' first: {e}") from e
        return self._baml_client

    @traced("baml_generate_intent")
    async def generate_intent(
        self,
        analysis: AnalysisResult,
        user_preferences: dict[str, Any] | None = None,
        target_provider: CloudProvider = CloudProvider.DIGITALOCEAN,
        target_tier: ScalingTier = ScalingTier.STARTER,
    ) -> DeploymentIntent:
        """Generate deployment intent using BAML.

        Args:
            analysis: Repository analysis result
            user_preferences: Optional user preferences
            target_provider: Target cloud provider
            target_tier: Target scaling tier

        Returns:
            Generated deployment intent

        Raises:
            BAMLCognitiveServiceError: If generation fails
        """
        b, baml_types = self._get_baml_client()

        # Scrub sensitive data before sending to LLM
        safe_env_vars = [
            SecretScrubber.scrub(v["key"] if isinstance(v, dict) else str(v)) for v in analysis.detected_env_vars[:20]
        ]
        safe_deps = [SecretScrubber.scrub(d) for d in list(analysis.dependencies.keys())[:20]]

        try:
            # Create input object for BAML function
            input_obj = baml_types.GenerateDeploymentIntentInput(
                project_type=analysis.project_type.value,
                package_manager=analysis.package_manager.value,
                node_version=analysis.node_version,
                has_database=analysis.has_database,
                has_docker=analysis.has_docker,
                detected_env_vars=safe_env_vars,
                dependencies=safe_deps,
                target_provider=target_provider.value,
                target_tier=target_tier.value,
            )

            # Call BAML function with type safety
            result = await b.GenerateDeploymentIntent(input=input_obj)

            # Convert BAML output to DeploymentIntent
            intent = self._convert_baml_output(
                result=result,
                analysis=analysis,
                target_provider=target_provider,
            )

            return intent

        except Exception as e:
            raise BAMLCognitiveServiceError(f"BAML intent generation failed: {e}") from e

    def _convert_baml_output(
        self,
        result: Any,
        analysis: AnalysisResult,
        target_provider: CloudProvider,
    ) -> DeploymentIntent:
        """Convert BAML output to DeploymentIntent model.

        Args:
            result: BAML GenerateDeploymentIntent output
            analysis: Original analysis
            target_provider: Cloud provider

        Returns:
            Converted DeploymentIntent
        """
        # Map BAML ScalingTier to Python enum
        tier_map = {
            "FREE": ScalingTier.FREE,
            "STARTER": ScalingTier.STARTER,
            "PROFESSIONAL": ScalingTier.PROFESSIONAL,
            "ENTERPRISE": ScalingTier.ENTERPRISE,
        }

        resources = ResourceSpec(
            cpu=result.resources.cpu,
            memory=result.resources.memory,
            storage=result.resources.storage,
        )

        scaling = ScalingConfig(
            min_instances=result.scaling.min_instances,
            max_instances=result.scaling.max_instances,
            auto_scale=result.scaling.auto_scale,
        )

        # Build environment variables from BAML output
        env_vars = []
        for env in result.environment_variables:
            env_vars.append(
                {
                    "key": env.key,
                    "classification": "SECRET" if env.is_secret else "CONFIG",
                    "is_required": env.is_required,
                }
            )

        intent = DeploymentIntent(
            version="1.0.0",
            project_type=analysis.project_type,
            cloud_provider=target_provider,
            region=result.region or get_default_region(target_provider),
            scaling_tier=tier_map.get(result.scaling_tier, ScalingTier.STARTER),
            resources=resources,
            scaling=scaling,
            environment_variables=env_vars if env_vars else analysis.detected_env_vars,
            build_command=result.build_settings.build_command or analysis.build_command,
            output_directory=result.build_settings.output_directory or analysis.output_directory,
        )

        # Generate ASCII diagram
        intent.ascii_diagram = ascii_renderer.render(intent)

        return intent

    @traced("baml_extract_env_vars")
    async def extract_environment_vars(
        self,
        code_snippets: list[str],
        dockerfile_content: str | None = None,
        config_files: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Extract environment variables from code and config files.

        Args:
            code_snippets: Source code snippets to analyze
            dockerfile_content: Optional Dockerfile content
            config_files: Optional config file contents (.env.example, etc.)

        Returns:
            List of extracted environment variable definitions
        """
        b, baml_types = self._get_baml_client()

        try:
            input_obj = baml_types.ExtractEnvVarsInput(
                code_snippets=code_snippets,
                dockerfile_content=dockerfile_content,
                config_files=config_files or [],
            )

            result = await b.ExtractEnvironmentVars(input=input_obj)

            # Convert to dict format
            return [
                {
                    "key": env.key,
                    "source": env.source,
                    "is_secret": env.is_secret,
                    "suggested_value": env.suggested_value,
                    "description": env.description,
                    "required": env.required,
                }
                for env in result
            ]
        except Exception as e:
            raise BAMLCognitiveServiceError(f"Environment variable extraction failed: {e}") from e

    @traced("baml_parse_infrastructure")
    async def parse_infrastructure(
        self,
        terraform_files: list[str],
        docker_compose: str | None = None,
        terraform_state: str | None = None,
    ) -> dict[str, Any]:
        """Parse existing infrastructure from Terraform/Docker files.

        Args:
            terraform_files: Terraform/OpenTofu file contents
            docker_compose: Optional docker-compose.yml content
            terraform_state: Optional terraform.tfstate content

        Returns:
            Parsed infrastructure definition
        """
        b, baml_types = self._get_baml_client()

        try:
            input_obj = baml_types.ParseInfrastructureInput(
                terraform_files=terraform_files,
                docker_compose=docker_compose,
                terraform_state=terraform_state,
            )

            result = await b.ParseExistingInfrastructure(input=input_obj)

            # Convert to dict format
            return {
                "provider": result.provider,
                "resources": [
                    {
                        "name": r.name,
                        "type": r.type,
                        "provider": r.provider,
                        "configuration": r.configuration,
                        "estimated_monthly_cost_usd": r.estimated_monthly_cost_usd,
                        "dependencies": r.dependencies,
                    }
                    for r in result.resources
                ],
                "detected_services": [
                    {
                        "name": s.name,
                        "type": s.type,
                        "version": s.version,
                        "managed": s.managed,
                    }
                    for s in result.detected_services
                ],
                "total_monthly_cost_usd": result.total_monthly_cost_usd,
                "notes": result.notes,
            }
        except Exception as e:
            raise BAMLCognitiveServiceError(f"Infrastructure parsing failed: {e}") from e

    @traced("baml_validate_deployment")
    async def validate_deployment(
        self,
        intent: DeploymentIntent,
        max_monthly_budget_usd: float | None = None,
    ) -> dict[str, Any]:
        """Validate a deployment specification.

        Args:
            intent: Deployment intent to validate
            max_monthly_budget_usd: Optional budget limit

        Returns:
            Validation result with errors, warnings, and suggestions
        """
        b, baml_types = self._get_baml_client()

        try:
            input_obj = baml_types.ValidateDeploymentInput(
                region=intent.region,
                scaling_tier=intent.scaling_tier.value,
                resources_cpu=intent.resources.cpu,
                resources_memory=intent.resources.memory,
                resources_storage=intent.resources.storage,
                min_instances=intent.scaling.min_instances,
                max_instances=intent.scaling.max_instances,
                auto_scale=intent.scaling.auto_scale,
                build_command=intent.build_command or "",
                output_directory=intent.output_directory or "",
                environment_variables=[
                    env.get("key", "") if isinstance(env, dict) else str(env) for env in intent.environment_variables
                ],
                estimated_monthly_cost_usd=intent.estimated_monthly_cost_usd,
                target_provider=intent.cloud_provider.value,
                max_monthly_budget_usd=max_monthly_budget_usd,
            )

            result = await b.ValidateDeploymentSpec(input=input_obj)

            # Convert to dict format
            def issue_to_dict(issue: Any) -> dict[str, Any]:
                return {
                    "severity": issue.severity,
                    "field": issue.field,
                    "message": issue.message,
                    "suggestion": issue.suggestion,
                }

            return {
                "is_valid": result.is_valid,
                "errors": [issue_to_dict(e) for e in result.errors],
                "warnings": [issue_to_dict(w) for w in result.warnings],
                "suggestions": [issue_to_dict(s) for s in result.suggestions],
                "cost_within_budget": result.cost_within_budget,
                "provider_compatible": result.provider_compatible,
            }
        except Exception as e:
            raise BAMLCognitiveServiceError(f"Deployment validation failed: {e}") from e

    @traced("baml_validate_credentials")
    async def validate_credentials(
        self,
        provider: str,
        has_api_key: bool = False,
        has_access_token: bool = False,
        has_project_id: bool = False,
        required_scopes: list[str] | None = None,
    ) -> dict[str, Any]:
        """Validate cloud provider credentials.

        Args:
            provider: Cloud provider name (e.g., "DIGITALOCEAN", "CLOUDFLARE")
            has_api_key: Whether an API key is available
            has_access_token: Whether an access token is available
            has_project_id: Whether a project ID is available
            required_scopes: List of required OAuth scopes

        Returns:
            Credential validation result
        """
        b, baml_types = self._get_baml_client()

        try:
            input_obj = baml_types.ValidateCredentialsInput(
                provider=provider,
                has_api_key=has_api_key,
                has_access_token=has_access_token,
                has_project_id=has_project_id,
                required_scopes=required_scopes or [],
            )

            result = await b.ValidateProviderCredentials(input=input_obj)

            return {
                "is_valid": result.is_valid,
                "missing_credentials": result.missing_credentials,
                "missing_scopes": result.missing_scopes,
                "message": result.message,
            }
        except Exception as e:
            raise BAMLCognitiveServiceError(f"Credential validation failed: {e}") from e


# Singleton instance
baml_cognitive_service = BAMLCognitiveService()


def get_cognitive_service() -> Any:
    """Get the appropriate cognitive service based on feature flag.

    Returns:
        BAMLCognitiveService if BAML is enabled, else CognitiveService
    """
    if is_baml_enabled():
        logger.info("Using BAML-based cognitive service")
        return baml_cognitive_service

    # Fall back to original service
    from src.services.cognitive_service import cognitive_service

    return cognitive_service
