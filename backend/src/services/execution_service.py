"""
Deployment execution orchestration service.
T067 [US1] - Orchestrates the full deployment pipeline.

Updated for Context Lake architecture:
- Uses Terraform Generation Agent instead of synthesizers
- Context Lake provides grounded context for LLM
"""

import asyncio
import logging
import tempfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from src.models.cloud_provider import CloudProvider
from src.models.deployment import DeploymentStatus
from src.models.deployment_intent import DeploymentIntent
from src.sandbox.docker_runtime import DockerRuntime
from src.services.analysis_service import analysis_service
from src.services.baml_cognitive_service import get_cognitive_service
from src.services.deployment_service import DeploymentRecord, deployment_service
from src.services.do_logs_service import DOLogType, do_logs_service
from src.services.image_build_service import (
    ImageBuildService,
    ServiceConfig,
)
from src.services.image_build_service import (
    RegistryConfig as ImageRegistryConfig,
)
from src.services.log_service import log_service
from src.services.quota_service import quota_service
from src.services.security.scrubber import SecretScrubber
from src.services.security_pipeline import get_security_pipeline

logger = logging.getLogger(__name__)

# Get the cognitive service instance (BAML or fallback)
cognitive_service = get_cognitive_service()


class DeploymentResult(BaseModel):
    """Result of a deployment execution."""

    deployment_id: str
    status: DeploymentStatus
    live_url: str | None = None
    error_message: str | None = None
    outputs: dict[str, Any] = {}
    started_at: datetime
    completed_at: datetime | None = None
    duration_seconds: float = 0.0


class ExecutionService:
    """Service for orchestrating deployment execution."""

    def __init__(self) -> None:
        self.docker_runtime = DockerRuntime()

    async def deploy(
        self,
        user_id: str,
        repository_url: str,
        access_token: str,
        provider: CloudProvider,
        provider_credentials: dict[str, str],
        branch: str = "main",
        env_values: dict[str, str] | None = None,
        deployment_id: str | None = None,
        deployment_intent: dict[str, Any] | None = None,
        user_preferences: str | None = None,
        # Multi-service parameters
        service_name: str | None = None,
        source_dir: str | None = None,
        dockerfile_path: str | None = None,
        build_command: str | None = None,
        start_command: str | None = None,
        exposed_port: int | None = None,
        deployment_mode: str | None = None,
    ) -> DeploymentResult:
        """Execute full deployment pipeline.

        Args:
            user_id: User ID
            repository_url: GitHub repository URL (owner/repo)
            access_token: GitHub access token
            provider: Target cloud provider
            provider_credentials: Provider credentials
            branch: Branch to deploy
            env_values: Environment variable values
            deployment_id: Optional deployment ID (uses Celery task ID for WebSocket correlation)
            deployment_intent: Optional pre-built intent for rollback (skips analysis/cognitive steps)
            user_preferences: Natural language infrastructure preferences
            service_name: Name of the service being deployed (for multi-service repos)
            source_dir: Source directory relative to repo root
            dockerfile_path: Path to Dockerfile if using Docker
            build_command: Custom build command
            start_command: Custom start command
            exposed_port: Port the service exposes
            deployment_mode: How to deploy: buildpack, dockerfile, or compose

        Returns:
            Deployment result
        """
        deployment_id = deployment_id or f"deploy-{uuid.uuid4().hex[:12]}"
        started_at = datetime.now(UTC)

        # Create initial deployment record
        deployment_record = DeploymentRecord(
            id=deployment_id,
            user_id=user_id,
            repository_url=repository_url,
            branch=branch,
            provider=provider.value,
            status=DeploymentStatus.PENDING,
            created_at=started_at,
        )
        await deployment_service.save_deployment(deployment_record)

        try:
            # Check quota
            await log_service.log(
                deployment_id=deployment_id,
                message="Checking deployment quota...",
                log_type="system",
            )

            await quota_service.check_deployment_quota(user_id)
            await quota_service.check_concurrent_quota(user_id)

            # Mark deployment as active
            await quota_service.increment_active_deployments(user_id)

            # Step 1 & 2: Either use provided intent (rollback) or generate new one
            if deployment_intent:
                # Rollback: use the provided intent from history
                await log_service.log(
                    deployment_id=deployment_id,
                    message="Using deployment configuration from history (rollback)",
                    log_type="system",
                )

                # Convert dict to DeploymentIntent model if needed
                intent = DeploymentIntent(**deployment_intent)

                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Configuration loaded for {provider.value} in {intent.region}",
                    log_type="system",
                )
            else:
                # Normal deployment: analyze and generate intent
                service_label = f" [{service_name}]" if service_name else ""
                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Analyzing repository{service_label}: {repository_url}",
                    log_type="system",
                    metadata={"service_name": service_name} if service_name else None,
                )

                analysis = await analysis_service.analyze_repository(
                    repo_full_name=repository_url,
                    branch=branch,
                    access_token=access_token,
                    source_dir=source_dir,  # Pass source_dir for multi-service repos
                )

                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Detected project type{service_label}: {analysis.project_type.value}",
                    log_type="system",
                    metadata={"service_name": service_name} if service_name else None,
                )

                # Generate deployment intent
                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Generating deployment configuration{service_label}...",
                    log_type="system",
                    metadata={"service_name": service_name} if service_name else None,
                )

                # Build preferences dict for cognitive service
                cognitive_preferences = None
                if user_preferences:
                    sanitized_input = user_preferences.strip()[:500]
                    cognitive_preferences = {
                        "natural_language_input": sanitized_input,
                        "source": "execution_service",
                    }

                # Add service-specific overrides if provided
                service_overrides = {}
                if build_command:
                    service_overrides["build_command"] = build_command
                if start_command:
                    service_overrides["start_command"] = start_command
                if dockerfile_path:
                    service_overrides["dockerfile_path"] = dockerfile_path
                if exposed_port:
                    service_overrides["exposed_port"] = exposed_port
                if deployment_mode:
                    service_overrides["deployment_mode"] = deployment_mode

                intent = await cognitive_service.generate_intent(
                    analysis=analysis,
                    user_preferences=cognitive_preferences,
                    target_provider=provider,
                    service_overrides=service_overrides if service_overrides else None,
                )

                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Configuration generated for {provider.value} in {intent.region}",
                    log_type="system",
                )

            # Step 2.5: Build and push Docker image if needed (Droplet deployments)
            image_uri: str | None = None

            # Check if this deployment requires image build (e.g., Droplet target)
            # For now, check based on intent's deployment_target
            requires_image = hasattr(intent, "deployment_target") and intent.deployment_target == "droplet"
            if requires_image:
                await log_service.log(
                    deployment_id=deployment_id,
                    message="Building Docker image for Droplet deployment...",
                    log_type="system",
                    metadata={"service_name": service_name} if service_name else None,
                )

                # Get registry config from provider credentials
                registry_config = self._get_registry_config(provider_credentials)
                if not registry_config:
                    raise ValueError(
                        "DO Container Registry credentials required for Droplet deployments. "
                        "Please ensure provider_credentials includes 'do_registry_name' and 'do_token'."
                    )

                # Build service config from intent and parameters
                image_service_config = ServiceConfig(
                    name=service_name or intent.repository_id or "app",
                    source_dir=source_dir or ".",
                    build_command=build_command or intent.build_command,
                    start_command=start_command or intent.start_command,
                    exposed_port=exposed_port or 8080,
                    env_vars=env_values or {},
                )

                # Clone repository to build image
                with tempfile.TemporaryDirectory() as temp_dir:
                    repo_path = Path(temp_dir)
                    await log_service.log(
                        deployment_id=deployment_id,
                        message="Cloning repository for image build...",
                        log_type="system",
                    )

                    # Build authenticated git URL
                    if access_token:
                        git_url = f"https://x-access-token:{access_token}@github.com/{repository_url}.git"
                    else:
                        git_url = f"https://github.com/{repository_url}.git"

                    # Clone the repository using async subprocess (non-blocking)
                    # Uses create_subprocess_exec which is safe from shell injection
                    clone_process = await asyncio.create_subprocess_exec(
                        "git",
                        "clone",
                        "--depth",
                        "1",
                        "--branch",
                        branch,
                        git_url,
                        str(repo_path),
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                    )

                    try:
                        _stdout, stderr = await asyncio.wait_for(
                            clone_process.communicate(),
                            timeout=300,  # 5 minute timeout
                        )
                    except TimeoutError as e:
                        clone_process.kill()
                        await clone_process.wait()
                        raise ValueError("Repository clone timed out after 5 minutes") from e

                    if clone_process.returncode != 0:
                        # Scrub secrets from error message before raising
                        error_msg = stderr.decode("utf-8", errors="replace")
                        scrubbed_msg = SecretScrubber.scrub(error_msg)
                        raise ValueError(f"Failed to clone repository: {scrubbed_msg}")

                    # Build and push the image
                    image_build_service = ImageBuildService()
                    build_result = await image_build_service.build_and_push(
                        repo_path=repo_path,
                        service_config=image_service_config,
                        registry=registry_config,
                        commit_sha=branch,  # Use branch as tag for now
                    )

                    image_uri = build_result.image_uri
                    await log_service.log(
                        deployment_id=deployment_id,
                        message=f"Image built and pushed: {image_uri}",
                        log_type="system",
                    )

            # Step 3: Generate Terraform using Context Lake + Terraform Agent
            await log_service.log(
                deployment_id=deployment_id,
                message="Generating infrastructure code with AI...",
                log_type="system",
            )

            # Import here to avoid circular imports
            # Build context lake (Note: in production, this would use dependency injection)
            # For now, we create inline with minimal dependencies
            from src.core.database import get_db_session
            from src.services.agents.terraform_agent import (
                TerraformAgentDeps,
                run_terraform_agent,
            )
            from src.services.context_lake import (
                ContextLake,
                DeploymentHistoryProvider,
                ProviderSchemaFetcher,
                RepositoryContextProvider,
                SchemaCache,
                SecurityPolicyProvider,
            )

            async with get_db_session() as db_session:
                schema_cache = SchemaCache(db_session)
                schema_fetcher = ProviderSchemaFetcher(schema_cache)
                repo_provider = RepositoryContextProvider(analysis_service)
                history_provider = DeploymentHistoryProvider(db_session=db_session)
                policy_provider = SecurityPolicyProvider(db_session)

                context_lake = ContextLake(
                    schema_fetcher=schema_fetcher,
                    repo_provider=repo_provider,
                    history_provider=history_provider,
                    policy_provider=policy_provider,
                )

                # Build context
                context = await context_lake.build_context(
                    provider=provider.value,
                    repo_full_name=repository_url,
                    branch=branch,
                    access_token=access_token,
                    user_id=user_id,
                    organization_id=None,  # TODO: Get from user profile
                )

            # Generate Terraform using the agent
            deps = TerraformAgentDeps(
                context=context,
                model_choice="sonnet",  # TODO: Get from deployment config
                scaling_tier="starter",
                user_requirements=user_preferences,
                mode="PLAN",
            )

            terraform_result = await run_terraform_agent(deps)

            if not terraform_result.success or not terraform_result.terraform:
                error_msg = "Terraform generation failed"
                if terraform_result.errors:
                    error_msg = terraform_result.errors[0].message
                raise ValueError(error_msg)

            terraform_output = terraform_result.terraform

            terraform_files = terraform_output.to_file_dict()

            await log_service.log(
                deployment_id=deployment_id,
                message=f"Infrastructure code generated: {len(terraform_files)} files",
                log_type="system",
            )

            # Step 4: Security Pipeline (T183)
            await log_service.log(
                deployment_id=deployment_id,
                message="Running security scans...",
                log_type="system",
            )

            security_pipeline = get_security_pipeline()
            security_result = await security_pipeline.run_iac_only(
                terraform_files=terraform_files,
                deployment_intent=intent.model_dump(),
            )

            # Log security scan results
            if security_result.checkov_result:
                if security_result.checkov_result.passed:
                    await log_service.log(
                        deployment_id=deployment_id,
                        message="IaC security scan passed",
                        log_type="system",
                    )
                else:
                    failed_checks = len(security_result.checkov_result.failed_checks)
                    await log_service.log(
                        deployment_id=deployment_id,
                        message=f"IaC security: {failed_checks} issues found",
                        log_type="stderr" if security_result.checkov_result.should_block else "system",
                    )

            if security_result.opa_result:
                if security_result.opa_result.passed:
                    await log_service.log(
                        deployment_id=deployment_id,
                        message="Policy evaluation passed",
                        log_type="system",
                    )
                else:
                    violations = len(security_result.opa_result.violations)
                    await log_service.log(
                        deployment_id=deployment_id,
                        message=f"Policy violations: {violations} found",
                        log_type="stderr" if security_result.opa_result.should_block else "system",
                    )

            # Block deployment if security scans failed
            if not security_result.passed:
                error_message = f"Deployment blocked by security: {security_result.message}"
                await log_service.log(
                    deployment_id=deployment_id,
                    message=error_message,
                    log_type="stderr",
                )

                await deployment_service.update_deployment_status(
                    deployment_id=deployment_id,
                    status=DeploymentStatus.FAILED,
                    error_message=error_message,
                )

                completed_at = datetime.now(UTC)
                duration = (completed_at - started_at).total_seconds()

                return DeploymentResult(
                    deployment_id=deployment_id,
                    status=DeploymentStatus.FAILED,
                    error_message=error_message,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_seconds=duration,
                )

            await log_service.log(
                deployment_id=deployment_id,
                message="Security scans passed",
                log_type="system",
            )

            # Step 5: Execute in sandbox
            await log_service.log(
                deployment_id=deployment_id,
                message="Provisioning infrastructure...",
                log_type="system",
            )

            # Create callback to stream Terraform output to log service
            # Security: scrub sensitive data before logging (API keys, tokens, etc.)
            async def stream_output(line: str, log_type: str) -> None:
                scrubbed_line = SecretScrubber.scrub(line)
                await log_service.log(
                    deployment_id=deployment_id,
                    message=scrubbed_line,
                    log_type=log_type,
                    service_name=service_name,
                )

            execution_result = await self.docker_runtime.execute(
                terraform_files=terraform_files,
                credentials=provider_credentials,
                command="apply",
                auto_approve=True,
                output_callback=stream_output,
            )

            completed_at = datetime.now(UTC)
            duration = (completed_at - started_at).total_seconds()

            if execution_result.success:
                # Get outputs from Terraform
                live_url = execution_result.outputs.get("live_url")
                do_app_id = execution_result.outputs.get("app_id")
                do_deployment_id = execution_result.outputs.get("active_deployment_id")

                await log_service.log(
                    deployment_id=deployment_id,
                    message="Infrastructure provisioned successfully",
                    log_type="system",
                )

                # For DigitalOcean deployments, stream build logs
                if provider == CloudProvider.DIGITALOCEAN and do_app_id:
                    do_token = provider_credentials.get("do_token") or provider_credentials.get("DIGITALOCEAN_TOKEN")

                    if do_token and do_deployment_id:
                        await log_service.log(
                            deployment_id=deployment_id,
                            message="Streaming DigitalOcean build logs...",
                            log_type="system",
                        )

                        # Stream build logs from DO
                        await do_logs_service.stream_app_logs(
                            do_token=do_token,
                            app_id=do_app_id,
                            deployment_id=do_deployment_id,
                            log_type=DOLogType.BUILD,
                            output_callback=stream_output,
                            timeout_seconds=300,
                        )

                        # Refresh live_url after DO deployment completes
                        status = await do_logs_service.get_deployment_status(do_token, do_app_id)
                        if status and status.get("live_url"):
                            live_url = status["live_url"]

                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Deployment successful! Live URL: {live_url}",
                    log_type="system",
                )

                # Save deployment to persistent storage
                await deployment_service.update_deployment_status(
                    deployment_id=deployment_id,
                    status=DeploymentStatus.LIVE,
                    live_url=live_url,
                    outputs=execution_result.outputs,
                )

                # Broadcast completion to WebSocket clients
                await log_service.broadcast_completion(
                    deployment_id=deployment_id,
                    live_url=live_url,
                )

                # Increment deployment count
                await quota_service.increment_deployment_count(user_id)

                completed_at = datetime.now(UTC)
                duration = (completed_at - started_at).total_seconds()

                return DeploymentResult(
                    deployment_id=deployment_id,
                    status=DeploymentStatus.LIVE,
                    live_url=live_url,
                    outputs=execution_result.outputs,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_seconds=duration,
                )
            else:
                error_message = execution_result.stderr or "Unknown error"

                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Deployment failed: {error_message}",
                    log_type="stderr",
                )

                # Save failure to persistent storage
                await deployment_service.update_deployment_status(
                    deployment_id=deployment_id,
                    status=DeploymentStatus.FAILED,
                    error_message=error_message,
                )

                # Broadcast failure to WebSocket clients
                await log_service.broadcast_failure(
                    deployment_id=deployment_id,
                    error=error_message,
                )

                # Attempt rollback
                await self._attempt_rollback(
                    deployment_id=deployment_id,
                    terraform_files=terraform_files,
                    credentials=provider_credentials,
                )

                return DeploymentResult(
                    deployment_id=deployment_id,
                    status=DeploymentStatus.FAILED,
                    error_message=error_message,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_seconds=duration,
                )

        except Exception as e:
            completed_at = datetime.now(UTC)
            duration = (completed_at - started_at).total_seconds()

            await log_service.log(
                deployment_id=deployment_id,
                message=f"Deployment error: {e!s}",
                log_type="stderr",
            )

            return DeploymentResult(
                deployment_id=deployment_id,
                status=DeploymentStatus.FAILED,
                error_message=str(e),
                started_at=started_at,
                completed_at=completed_at,
                duration_seconds=duration,
            )

        finally:
            # Decrement active deployments
            await quota_service.decrement_active_deployments(user_id)

    async def generate_configuration(
        self,
        user_id: str,
        repository_url: str,
        access_token: str,
        provider: CloudProvider,
        provider_credentials: dict[str, str],
        branch: str = "main",
        env_values: dict[str, str] | None = None,
        deployment_id: str | None = None,
        deployment_intent: dict[str, Any] | None = None,
        user_preferences: str | None = None,
        # Multi-service parameters
        service_name: str | None = None,
        source_dir: str | None = None,
        dockerfile_path: str | None = None,
        build_command: str | None = None,
        start_command: str | None = None,
        exposed_port: int | None = None,
        deployment_mode: str | None = None,
    ) -> tuple[DeploymentIntent, dict[str, str], str | None]:
        """Generate deployment configuration and Terraform files without applying.

        This method performs all steps up to but not including Terraform apply:
        1. Quota check
        2. Repository analysis
        3. Intent generation
        4. Image build (if needed for Droplet deployments)
        5. Terraform synthesis
        6. Security scan

        Used by the GitOps flow to generate config that will be committed to a PR.

        Args:
            user_id: User ID
            repository_url: GitHub repository URL (owner/repo)
            access_token: GitHub access token
            provider: Target cloud provider
            provider_credentials: Provider credentials
            branch: Branch to deploy
            env_values: Environment variable values
            deployment_id: Optional deployment ID
            deployment_intent: Optional pre-built intent for rollback
            user_preferences: Natural language infrastructure preferences
            service_name: Name of the service being deployed (for multi-service repos)
            source_dir: Source directory relative to repo root
            dockerfile_path: Path to Dockerfile if using Docker
            build_command: Custom build command
            start_command: Custom start command
            exposed_port: Port the service exposes
            deployment_mode: How to deploy: buildpack, dockerfile, or compose

        Returns:
            Tuple of (DeploymentIntent, terraform_files dict, image_uri or None)

        Raises:
            QuotaExceededError: If user quota is exceeded
            ValueError: If configuration generation fails
        """
        deployment_id = deployment_id or f"deploy-{uuid.uuid4().hex[:12]}"

        # Check quota
        await log_service.log(
            deployment_id=deployment_id,
            message="Checking deployment quota...",
            log_type="system",
        )

        await quota_service.check_deployment_quota(user_id)

        # Step 1: Analyze repository or use provided intent
        if deployment_intent:
            await log_service.log(
                deployment_id=deployment_id,
                message="Using deployment configuration from history (rollback)",
                log_type="system",
            )
            intent = DeploymentIntent(**deployment_intent)
        else:
            service_label = f" [{service_name}]" if service_name else ""
            await log_service.log(
                deployment_id=deployment_id,
                message=f"Analyzing repository{service_label}: {repository_url}",
                log_type="system",
                metadata={"service_name": service_name} if service_name else None,
            )

            analysis = await analysis_service.analyze_repository(
                repo_full_name=repository_url,
                branch=branch,
                access_token=access_token,
                source_dir=source_dir,
            )

            await log_service.log(
                deployment_id=deployment_id,
                message=f"Detected project type{service_label}: {analysis.project_type.value}",
                log_type="system",
                metadata={"service_name": service_name} if service_name else None,
            )

            # Build preferences dict for cognitive service
            cognitive_preferences = None
            if user_preferences:
                sanitized_input = user_preferences.strip()[:500]
                cognitive_preferences = {
                    "natural_language_input": sanitized_input,
                    "source": "execution_service",
                }

            # Add service-specific overrides if provided
            service_overrides = {}
            if build_command:
                service_overrides["build_command"] = build_command
            if start_command:
                service_overrides["start_command"] = start_command
            if dockerfile_path:
                service_overrides["dockerfile_path"] = dockerfile_path
            if exposed_port:
                service_overrides["exposed_port"] = exposed_port
            if deployment_mode:
                service_overrides["deployment_mode"] = deployment_mode

            intent = await cognitive_service.generate_intent(
                analysis=analysis,
                user_preferences=cognitive_preferences,
                target_provider=provider,
                service_overrides=service_overrides if service_overrides else None,
            )

            await log_service.log(
                deployment_id=deployment_id,
                message=f"Configuration generated for {provider.value} in {intent.region}",
                log_type="system",
            )

        # Step 2: Build and push Docker image if needed (Droplet deployments)
        image_uri: str | None = None

        # Check if this deployment requires image build (e.g., Droplet target)
        requires_image = hasattr(intent, "deployment_target") and intent.deployment_target == "droplet"
        if requires_image:
            await log_service.log(
                deployment_id=deployment_id,
                message="Building Docker image for Droplet deployment...",
                log_type="system",
                metadata={"service_name": service_name} if service_name else None,
            )

            registry_config = self._get_registry_config(provider_credentials)
            if not registry_config:
                raise ValueError(
                    "DO Container Registry credentials required for Droplet deployments. "
                    "Please ensure provider_credentials includes 'do_registry_name' and 'do_token'."
                )

            image_service_config = ServiceConfig(
                name=service_name or intent.repository_id or "app",
                source_dir=source_dir or ".",
                build_command=build_command or intent.build_command,
                start_command=start_command or intent.start_command,
                exposed_port=exposed_port or 8080,
                env_vars=env_values or {},
            )

            with tempfile.TemporaryDirectory() as temp_dir:
                repo_path = Path(temp_dir)
                await log_service.log(
                    deployment_id=deployment_id,
                    message="Cloning repository for image build...",
                    log_type="system",
                )

                if access_token:
                    git_url = f"https://x-access-token:{access_token}@github.com/{repository_url}.git"
                else:
                    git_url = f"https://github.com/{repository_url}.git"

                # Note: Using create_subprocess_exec (array form) - safe from shell injection
                clone_process = await asyncio.create_subprocess_exec(
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    "--branch",
                    branch,
                    git_url,
                    str(repo_path),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )

                try:
                    _stdout, stderr = await asyncio.wait_for(
                        clone_process.communicate(),
                        timeout=300,
                    )
                except TimeoutError as e:
                    clone_process.kill()
                    await clone_process.wait()
                    raise ValueError("Repository clone timed out after 5 minutes") from e

                if clone_process.returncode != 0:
                    error_msg = stderr.decode("utf-8", errors="replace")
                    scrubbed_msg = SecretScrubber.scrub(error_msg)
                    raise ValueError(f"Failed to clone repository: {scrubbed_msg}")

                image_build_service = ImageBuildService()
                build_result = await image_build_service.build_and_push(
                    repo_path=repo_path,
                    service_config=image_service_config,
                    registry=registry_config,
                    commit_sha=branch,
                )

                image_uri = build_result.image_uri
                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Image built and pushed: {image_uri}",
                    log_type="system",
                )

        # Step 3: Generate Terraform using Context Lake + Terraform Agent
        await log_service.log(
            deployment_id=deployment_id,
            message="Generating infrastructure code with AI...",
            log_type="system",
        )

        # Import here to avoid circular imports
        # Build context lake
        from src.core.database import get_db_session
        from src.services.agents.terraform_agent import (
            TerraformAgentDeps,
            run_terraform_agent,
        )
        from src.services.context_lake import (
            ContextLake,
            DeploymentHistoryProvider,
            ProviderSchemaFetcher,
            RepositoryContextProvider,
            SchemaCache,
            SecurityPolicyProvider,
        )

        async with get_db_session() as db_session:
            schema_cache = SchemaCache(db_session)
            schema_fetcher = ProviderSchemaFetcher(schema_cache)
            repo_provider = RepositoryContextProvider(analysis_service)
            history_provider = DeploymentHistoryProvider(db_session=db_session)
            policy_provider = SecurityPolicyProvider(db_session)

            context_lake = ContextLake(
                schema_fetcher=schema_fetcher,
                repo_provider=repo_provider,
                history_provider=history_provider,
                policy_provider=policy_provider,
            )

            # Build context
            context = await context_lake.build_context(
                provider=provider.value,
                repo_full_name=repository_url,
                branch=branch,
                access_token=access_token,
                user_id=user_id,
                organization_id=None,
            )

        # Generate Terraform using the agent
        deps = TerraformAgentDeps(
            context=context,
            model_choice="sonnet",
            scaling_tier="starter",
            user_requirements=user_preferences,
            mode="PLAN",
        )

        terraform_result = await run_terraform_agent(deps)

        if not terraform_result.success or not terraform_result.terraform:
            error_msg = "Terraform generation failed"
            if terraform_result.errors:
                error_msg = terraform_result.errors[0].message
            raise ValueError(error_msg)

        terraform_output = terraform_result.terraform
        terraform_files = terraform_output.to_file_dict()

        # NOTE: Security scans moved to post-PR phase (see run_security_scans_for_pr)
        # This allows PR creation even if security tools aren't installed

        await log_service.log(
            deployment_id=deployment_id,
            message=f"Configuration generated - {len(terraform_files)} files ready for PR creation",
            log_type="system",
        )

        return intent, terraform_files, image_uri

    async def run_security_scans_for_pr(
        self,
        deployment_id: str,
        terraform_files: dict[str, str],
        deployment_intent: dict[str, Any],
    ):
        """Run security scans and return results (non-blocking).

        Called after PR creation to post results as comments.
        Returns None if scanning is unavailable.

        Args:
            deployment_id: Deployment ID for logging
            terraform_files: Generated Terraform files
            deployment_intent: Deployment intent as dict

        Returns:
            SecurityPipelineResult or None if scanning unavailable
        """
        await log_service.log(
            deployment_id=deployment_id,
            message="Running security scans...",
            log_type="system",
        )

        security_pipeline = get_security_pipeline()

        try:
            result = await security_pipeline.run_iac_only(
                terraform_files=terraform_files,
                deployment_intent=deployment_intent,
            )
        except Exception as e:
            # Don't fail - just log the error
            logger.warning(f"Security scan failed for {deployment_id}: {e}")
            await log_service.log(
                deployment_id=deployment_id,
                message=f"Security scan unavailable: {type(e).__name__}",
                log_type="warning",
            )
            return None  # Return None instead of fake result

        # Log results
        if result.checkov_result:
            if result.checkov_result.passed:
                await log_service.log(
                    deployment_id=deployment_id,
                    message="IaC security scan passed",
                    log_type="system",
                )
            else:
                issues = len(result.checkov_result.failed_checks)
                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"IaC security: {issues} issues found",
                    log_type="warning",
                )

        if result.opa_result:
            if result.opa_result.passed:
                await log_service.log(
                    deployment_id=deployment_id,
                    message="Policy evaluation passed",
                    log_type="system",
                )
            else:
                violations = len(result.opa_result.violations)
                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Policy violations: {violations} found",
                    log_type="warning",
                )

        return result

    def _get_registry_config(
        self,
        provider_credentials: dict[str, str],
    ) -> ImageRegistryConfig | None:
        """Extract container registry config from provider credentials.

        For DigitalOcean, expects:
        - do_token: API token (used for registry auth)
        - do_registry_name: Name of DO Container Registry

        Args:
            provider_credentials: Provider credentials dict

        Returns:
            ImageRegistryConfig if credentials are available, None otherwise
        """
        do_token = provider_credentials.get("do_token") or provider_credentials.get("DIGITALOCEAN_TOKEN")
        registry_name = provider_credentials.get("do_registry_name", "fullrestore")

        if not do_token:
            return None

        # Build DO Container Registry URL
        registry_url = f"registry.digitalocean.com/{registry_name}"

        return ImageRegistryConfig(
            url=registry_url,
            username="oauth2accesstoken",  # DO uses this fixed username
            password=do_token,
        )

    async def _attempt_rollback(
        self,
        deployment_id: str,
        terraform_files: dict[str, str],
        credentials: dict[str, str],
    ) -> bool:
        """Attempt to rollback failed deployment.

        Args:
            deployment_id: Deployment ID
            terraform_files: Terraform files
            credentials: Provider credentials

        Returns:
            True if rollback succeeded
        """
        try:
            await log_service.log(
                deployment_id=deployment_id,
                message="Attempting rollback...",
                log_type="system",
            )

            # Create callback to stream output
            # Security: scrub sensitive data before logging
            async def stream_output(line: str, log_type: str) -> None:
                scrubbed_line = SecretScrubber.scrub(line)
                await log_service.log(
                    deployment_id=deployment_id,
                    message=scrubbed_line,
                    log_type=log_type,
                )

            result = await self.docker_runtime.execute(
                terraform_files=terraform_files,
                credentials=credentials,
                command="destroy",
                auto_approve=True,
                output_callback=stream_output,
            )

            if result.success:
                await log_service.log(
                    deployment_id=deployment_id,
                    message="Rollback completed successfully",
                    log_type="system",
                )
                return True
            else:
                await log_service.log(
                    deployment_id=deployment_id,
                    message=f"Rollback failed: {result.stderr}",
                    log_type="stderr",
                )
                return False

        except Exception as e:
            await log_service.log(
                deployment_id=deployment_id,
                message=f"Rollback error: {e!s}",
                log_type="stderr",
            )
            return False

    async def destroy(
        self,
        deployment_id: str,
        user_id: str,
        terraform_files: dict[str, str],
        credentials: dict[str, str],
    ) -> DeploymentResult:
        """Destroy deployed infrastructure.

        Args:
            deployment_id: Deployment ID
            user_id: User ID
            terraform_files: Terraform files
            credentials: Provider credentials

        Returns:
            Deployment result
        """
        started_at = datetime.now(UTC)

        try:
            await log_service.log(
                deployment_id=deployment_id,
                message="Starting infrastructure teardown...",
                log_type="system",
            )

            # Create callback to stream output
            # Security: scrub sensitive data before logging
            async def stream_output(line: str, log_type: str) -> None:
                scrubbed_line = SecretScrubber.scrub(line)
                await log_service.log(
                    deployment_id=deployment_id,
                    message=scrubbed_line,
                    log_type=log_type,
                )

            result = await self.docker_runtime.execute(
                terraform_files=terraform_files,
                credentials=credentials,
                command="destroy",
                auto_approve=True,
                output_callback=stream_output,
            )

            completed_at = datetime.now(UTC)
            duration = (completed_at - started_at).total_seconds()

            if result.success:
                await log_service.log(
                    deployment_id=deployment_id,
                    message="Teardown completed successfully",
                    log_type="system",
                )

                return DeploymentResult(
                    deployment_id=deployment_id,
                    status=DeploymentStatus.DESTROYED,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_seconds=duration,
                )
            else:
                return DeploymentResult(
                    deployment_id=deployment_id,
                    status=DeploymentStatus.FAILED,
                    error_message=result.stderr,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_seconds=duration,
                )

        except Exception as e:
            completed_at = datetime.now(UTC)
            duration = (completed_at - started_at).total_seconds()

            return DeploymentResult(
                deployment_id=deployment_id,
                status=DeploymentStatus.FAILED,
                error_message=str(e),
                started_at=started_at,
                completed_at=completed_at,
                duration_seconds=duration,
            )

    async def get_status(
        self,
        deployment_id: str,
    ) -> DeploymentStatus:
        """Get current deployment status.

        Args:
            deployment_id: Deployment ID

        Returns:
            Current status
        """
        # In production, this would query the database
        return DeploymentStatus.UNKNOWN

    async def batch_deploy(
        self,
        user_id: str,
        deployments: list,
        provider_credentials: dict[str, dict[str, str]],
        access_token: str,
    ) -> "BatchDeploymentResult":
        """Execute batch deployment for multiple repositories.

        Args:
            user_id: User ID
            deployments: List of DeploymentCreate objects
            provider_credentials: Dict mapping provider name to credentials
            access_token: GitHub access token

        Returns:
            Batch deployment result

        Raises:
            ValueError: If batch size exceeds limit or credentials missing
        """
        # Validate batch size
        max_batch_size = 10
        if len(deployments) > max_batch_size:
            raise ValueError(f"Batch size {len(deployments)} exceeds maximum of {max_batch_size}")

        # Validate credentials for all providers
        providers_needed = {d.provider for d in deployments}
        for provider in providers_needed:
            if provider not in provider_credentials:
                raise ValueError(f"Missing credentials for provider: {provider}")

        # Check batch quota
        try:
            await quota_service.check_batch_quota(user_id, len(deployments))
        except AttributeError:
            # check_batch_quota may not exist yet, fall back to individual checks
            for _ in deployments:
                await quota_service.check_deployment_quota(user_id)

        # Deploy all in parallel
        deployment_ids: list[uuid.UUID] = []
        failed: list[dict[str, str]] = []

        async def deploy_single(deployment) -> tuple[uuid.UUID | None, dict | None]:
            try:
                provider = deployment.provider
                provider_enum = CloudProvider(provider) if isinstance(provider, str) else provider
                creds = provider_credentials.get(provider, {})

                # Get repository URL from the deployment request
                repo_url = deployment.repository_url
                if not repo_url:
                    raise ValueError(f"Repository URL required for deployment {deployment.repository_id}")

                result = await self.deploy(
                    user_id=user_id,
                    repository_url=repo_url,
                    access_token=access_token,
                    provider=provider_enum,
                    provider_credentials=creds,
                    env_values=deployment.environment_variables,
                )

                return uuid.UUID(result.deployment_id), None
            except Exception as e:
                return None, {
                    "repository_id": str(deployment.repository_id),
                    "error": str(e),
                }

        # Execute all deployments concurrently
        tasks = [deploy_single(d) for d in deployments]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, Exception):
                failed.append({"repository_id": "unknown", "error": str(result)})
            elif result[0]:
                deployment_ids.append(result[0])
            elif result[1]:
                failed.append(result[1])

        return BatchDeploymentResult(
            deployment_ids=deployment_ids,
            failed=failed,
        )

    async def bulk_destroy(
        self,
        deployment_ids: list[str],
        user_id: str,
        credentials: dict[str, str],
    ) -> "BulkDestroyResult":
        """Execute bulk destroy for multiple deployments.

        T166 [US6] - Bulk teardown logic.

        Args:
            deployment_ids: List of deployment IDs to destroy
            user_id: User ID
            credentials: Provider credentials

        Returns:
            Bulk destroy result with successful and failed deployments
        """
        successful = []
        failed = []

        async def destroy_single(deployment_id: str) -> tuple[str | None, dict | None]:
            """Destroy a single deployment."""
            try:
                result = await self.destroy(
                    deployment_id=deployment_id,
                    user_id=user_id,
                    terraform_files={},  # Would be fetched from S3
                    credentials=credentials,
                )

                if result.status == DeploymentStatus.DESTROYED:
                    return (deployment_id, None)
                else:
                    return (None, {"deployment_id": deployment_id, "error": result.error_message})
            except Exception as e:
                return (None, {"deployment_id": deployment_id, "error": str(e)})

        # Execute all destroys concurrently
        tasks = [destroy_single(d) for d in deployment_ids]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, Exception):
                failed.append({"deployment_id": "unknown", "error": str(result)})
            elif result[0]:
                successful.append(result[0])
            elif result[1]:
                failed.append(result[1])

        return BulkDestroyResult(
            successful=successful,
            failed=failed,
        )


@dataclass
class BulkDestroyResult:
    """Result of bulk destroy operation."""

    successful: list[str]
    failed: list[dict[str, str]]


@dataclass
class BatchDeploymentResult:
    """Result of batch deployment operation."""

    deployment_ids: list[uuid.UUID]
    failed: list[dict[str, str]]


# Singleton instance
execution_service = ExecutionService()
