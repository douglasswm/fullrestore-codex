"""Repository context provider for Context Lake.

Wraps the existing AnalysisService to provide repository context
including project type, dependencies, and environment variables.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from .base import DetectedEnvVar

if TYPE_CHECKING:
    from src.services.analysis_service import AnalysisService


@dataclass
class RepositoryContext:
    """Repository context for the Context Lake.

    Contains the analysis result and extracted services/env vars
    in a format suitable for Terraform generation context.
    """

    analysis: Any | None  # AnalysisResult from analysis_service
    services: list[Any]  # DetectedService or similar
    env_vars: list[DetectedEnvVar]


class RepositoryContextProvider:
    """Provides repository context by wrapping AnalysisService.

    This adapter transforms AnalysisService output into the format
    needed by the Context Lake for Terraform generation.

    Usage:
        analysis_service = AnalysisService()
        provider = RepositoryContextProvider(analysis_service)
        context = await provider.get_context("owner/repo", "main", token)
    """

    # Patterns that suggest a variable is a secret
    SECRET_PATTERNS: ClassVar[list[str]] = [
        "SECRET",
        "PASSWORD",
        "KEY",
        "TOKEN",
        "API_KEY",
        "PRIVATE",
        "CREDENTIAL",
        "AUTH",
        "APIKEY",
        "ACCESS",
        "SIGNING",
    ]

    def __init__(self, analysis_service: AnalysisService) -> None:
        """Initialize with an AnalysisService instance.

        Args:
            analysis_service: The analysis service to wrap
        """
        self.analysis_service = analysis_service

    async def get_context(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
    ) -> RepositoryContext:
        """Get repository context for the Context Lake.

        Analyzes the repository and extracts:
        - Project type and framework detection
        - Build/start commands
        - Environment variables with secret classification
        - Detected services (for monorepos)

        Args:
            repo_full_name: GitHub repo in owner/name format
            branch: Git branch to analyze
            access_token: GitHub access token for API access

        Returns:
            RepositoryContext with analysis, services, and env vars
        """
        # Use existing analysis service
        analysis = await self.analysis_service.analyze_repository(
            repo_full_name=repo_full_name,
            branch=branch,
            access_token=access_token,
        )

        # Extract detected services
        services = self._extract_services(analysis)

        # Extract environment variables with classification
        env_vars = self._extract_env_vars(analysis)

        return RepositoryContext(
            analysis=analysis,
            services=services,
            env_vars=env_vars,
        )

    def _extract_services(self, analysis: Any) -> list[Any]:
        """Extract detected services from analysis result.

        Handles both single-service repos and monorepos.

        Args:
            analysis: AnalysisResult from analysis_service

        Returns:
            List of detected services
        """
        if not analysis:
            return []

        # Check for monorepo analysis
        if (
            hasattr(analysis, "monorepo_analysis")
            and analysis.monorepo_analysis
            and hasattr(analysis.monorepo_analysis, "services")
        ):
            return analysis.monorepo_analysis.services

        # Single service - create from analysis result
        services = []
        if analysis:
            # Build a service representation from the analysis
            project_type = getattr(analysis, "project_type", "unknown")
            # project_type may be an enum, convert to string
            project_type_str = project_type.value if hasattr(project_type, "value") else str(project_type)

            service_data = {
                "name": project_type_str,
                "path": "/",
                "project_type": project_type_str,
                "framework_version": getattr(analysis, "framework_version", None),
                "build_command": getattr(analysis, "build_command", None),
                "output_directory": getattr(analysis, "output_directory", None),
                "node_version": getattr(analysis, "node_version", None),
                "package_manager": str(getattr(analysis, "package_manager", "unknown")),
                "has_database": getattr(analysis, "has_database", False),
                "has_docker": getattr(analysis, "has_docker", False),
            }
            services.append(service_data)

        return services

    def _extract_env_vars(self, analysis: Any) -> list[DetectedEnvVar]:
        """Extract environment variables with secret classification.

        Examines detected env vars and classifies them as secrets
        based on naming patterns.

        Args:
            analysis: AnalysisResult from analysis_service

        Returns:
            List of DetectedEnvVar with classification
        """
        env_vars: list[DetectedEnvVar] = []

        if not analysis:
            return env_vars

        # Handle detected_env_vars as list of strings
        if hasattr(analysis, "detected_env_vars") and analysis.detected_env_vars:
            for env in analysis.detected_env_vars:
                # Handle both string and object formats
                if isinstance(env, str):
                    env_name = env
                    source = "analysis"
                elif hasattr(env, "name"):
                    env_name = env.name
                    source = getattr(env, "source_file", "analysis") or "analysis"
                elif hasattr(env, "key"):
                    env_name = env.key
                    source = getattr(env, "source_file", "analysis") or "analysis"
                else:
                    continue

                env_vars.append(
                    DetectedEnvVar(
                        name=env_name,
                        source=source,
                        is_secret=self._is_secret_name(env_name),
                    )
                )

        # Also check environment_variables list if present
        if hasattr(analysis, "environment_variables") and analysis.environment_variables:
            for env in analysis.environment_variables:
                if isinstance(env, str):
                    env_name = env
                elif hasattr(env, "name"):
                    env_name = env.name
                else:
                    continue

                # Avoid duplicates
                existing_names = {e.name for e in env_vars}
                if env_name not in existing_names:
                    env_vars.append(
                        DetectedEnvVar(
                            name=env_name,
                            source="environment_variables",
                            is_secret=self._is_secret_name(env_name),
                        )
                    )

        return env_vars

    def _is_secret_name(self, name: str) -> bool:
        """Check if an environment variable name suggests it's a secret.

        Uses common naming patterns to identify likely secrets.

        Args:
            name: Environment variable name

        Returns:
            True if the name suggests a secret value
        """
        upper_name = name.upper()
        return any(pattern in upper_name for pattern in self.SECRET_PATTERNS)
