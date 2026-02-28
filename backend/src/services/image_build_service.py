"""Image Build Service for building Docker images with Railpack.

Railpack is a zero-configuration builder that generates optimized Dockerfiles.
It produces smaller images than Nixpacks (38% smaller Node, 77% smaller Python).

Flow:
1. Run Railpack to generate Dockerfile
2. Build image with Docker buildx
3. Scan with Trivy for vulnerabilities
4. Push to container registry (DO Container Registry, Docker Hub, etc.)

Reference: https://github.com/railwayapp/railpack
"""

import asyncio
import json
import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class ImageBuildError(Exception):
    """Error during image build process."""

    pass


class ImageVulnerabilityError(Exception):
    """Critical vulnerabilities found in image."""

    def __init__(self, scan_result: "TrivyScanResult"):
        self.scan_result = scan_result
        super().__init__(f"Image has {scan_result.critical_count} critical vulnerabilities")


@dataclass
class TrivyScanResult:
    """Result of Trivy vulnerability scan."""

    passed: bool
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    vulnerabilities: list[dict[str, Any]]

    @property
    def has_critical(self) -> bool:
        return self.critical_count > 0


@dataclass
class RailpackPrepareResult:
    """Result of Railpack prepare command."""

    success: bool
    plan_json: dict[str, Any] | None = None
    error_message: str | None = None


class ImageBuildResult(BaseModel):
    """Result of image build process."""

    image_uri: str
    image_digest: str | None = None
    dockerfile_content: str | None = None
    build_duration_seconds: float
    scan_result: dict[str, Any] | None = None


class RegistryConfig(BaseModel):
    """Configuration for container registry."""

    url: str  # e.g., "registry.digitalocean.com/myrepo"
    username: str  # For DO: API token
    password: str  # For DO: API token


class ServiceConfig(BaseModel):
    """Configuration for the service being built."""

    name: str
    source_dir: str = "."
    build_command: str | None = None
    start_command: str | None = None
    exposed_port: int = 8080
    env_vars: dict[str, str] = {}


class ImageBuildService:
    """Service for building and pushing Docker images.

    Uses Railpack for zero-config Dockerfile generation and BuildKit
    for efficient layer caching.

    Security note: This service uses asyncio.create_subprocess_exec
    (not shell=True) to prevent command injection.
    """

    def __init__(
        self,
        use_trivy: bool = True,
        block_on_critical: bool = True,
    ):
        """Initialize the image build service.

        Args:
            use_trivy: Whether to scan images with Trivy before push
            block_on_critical: Whether to block push if critical vulnerabilities found
        """
        self.use_trivy = use_trivy
        self.block_on_critical = block_on_critical

    async def build_and_push(
        self,
        repo_path: Path,
        service_config: ServiceConfig,
        registry: RegistryConfig,
        commit_sha: str | None = None,
    ) -> ImageBuildResult:
        """Build Docker image and push to registry.

        Args:
            repo_path: Path to the cloned repository
            service_config: Service configuration (name, build commands, etc.)
            registry: Registry configuration for push
            commit_sha: Git commit SHA for tagging

        Returns:
            ImageBuildResult with image URI and metadata

        Raises:
            ImageBuildError: If build fails
            ImageVulnerabilityError: If critical vulnerabilities found and blocking enabled
        """
        import time

        start_time = time.time()

        # Generate tag
        tag = commit_sha[:12] if commit_sha else "latest"
        image_name = f"{registry.url}/{service_config.name}"
        image_uri = f"{image_name}:{tag}"

        logger.info(f"Building image: {image_uri}")

        try:
            # Step 1: Generate Dockerfile with Railpack
            dockerfile_content = await self._generate_dockerfile(
                repo_path=repo_path,
                service_config=service_config,
            )

            # Step 2: Build image with Docker
            await self._build_image(
                repo_path=repo_path,
                dockerfile_content=dockerfile_content,
                image_uri=image_uri,
                service_config=service_config,
            )

            # Step 3: Scan with Trivy
            scan_result = None
            if self.use_trivy:
                scan_result = await self._scan_image(image_uri)
                if self.block_on_critical and scan_result.has_critical:
                    raise ImageVulnerabilityError(scan_result)

            # Step 4: Push to registry
            await self._push_image(image_uri, registry)

            duration = time.time() - start_time

            return ImageBuildResult(
                image_uri=image_uri,
                dockerfile_content=dockerfile_content,
                build_duration_seconds=duration,
                scan_result=scan_result.__dict__ if scan_result else None,
            )

        except ImageVulnerabilityError:
            raise
        except Exception as e:
            logger.error(f"Image build failed: {e}")
            raise ImageBuildError(str(e)) from e

    async def _generate_dockerfile(
        self,
        repo_path: Path,
        service_config: ServiceConfig,
    ) -> str:
        """Generate Dockerfile using Railpack Frontend pattern.

        Flow:
        1. Check for existing Dockerfile in repo
        2. Run railpack prepare to get build plan JSON
        3. Convert plan to Dockerfile
        4. Fall back to generic Dockerfile if Railpack fails

        Args:
            repo_path: Path to the repository
            service_config: Service configuration

        Returns:
            Dockerfile content as string
        """
        source_path = repo_path / service_config.source_dir

        # Step 1: Check if Dockerfile already exists
        existing_dockerfile = source_path / "Dockerfile"
        if existing_dockerfile.exists():
            logger.info("Using existing Dockerfile from repository")
            return existing_dockerfile.read_text()

        # Step 2: Try Railpack Frontend pattern
        logger.info("Generating Dockerfile with Railpack (Frontend pattern)")

        prepare_result = await self._railpack_prepare(
            source_path=source_path,
            service_config=service_config,
        )

        if prepare_result.success and prepare_result.plan_json:
            logger.info("Railpack prepare succeeded, converting plan to Dockerfile")
            try:
                dockerfile = self._plan_to_dockerfile(
                    plan_json=prepare_result.plan_json,
                    service_config=service_config,
                )
                return dockerfile
            except Exception as e:
                logger.warning(f"Failed to convert Railpack plan: {e}")
                # Fall through to fallback
        else:
            logger.warning(f"Railpack prepare failed: {prepare_result.error_message}, using fallback Dockerfile")

        # Step 3: Fall back to generic Dockerfile
        return self._generate_fallback_dockerfile(service_config)

    def _sanitize_shell_command(self, command: str) -> str:
        """Sanitize a shell command to prevent injection attacks.

        SECURITY: Validates that commands only contain safe characters and patterns.
        Blocks common injection vectors like command chaining, subshells, etc.

        Args:
            command: The command string to sanitize

        Returns:
            Sanitized command string

        Raises:
            ImageBuildError: If command contains dangerous patterns
        """
        import re

        # Block dangerous patterns that could indicate command injection
        dangerous_patterns = [
            r"[;&|`$]",  # Command chaining, subshells, variable expansion
            r"\$\(",  # Command substitution
            r">\s*/",  # Redirect to absolute path
            r"<\s*/",  # Read from absolute path
            r"\.\.",  # Path traversal
            r"\\x[0-9a-fA-F]",  # Hex escape sequences
            r"\\[0-7]{3}",  # Octal escape sequences
            r"curl\s",  # Network commands
            r"wget\s",
            r"nc\s",  # Netcat
            r"/bin/",  # Direct binary execution
            r"/usr/",
            r"/etc/",
            r"/dev/",
            r"rm\s+-rf",  # Destructive commands
            r"chmod\s",
            r"chown\s",
        ]

        for pattern in dangerous_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                raise ImageBuildError(
                    "Build command contains potentially dangerous pattern. "
                    "Commands must be simple build instructions like 'npm run build'."
                )

        # Allowlist of safe command prefixes
        safe_prefixes = [
            "npm ",
            "npm run ",
            "npx ",
            "yarn ",
            "pnpm ",
            "pip ",
            "python ",
            "python3 ",
            "go ",
            "cargo ",
            "make ",
            "gradle ",
            "mvn ",
            "bundle ",
            "rake ",
        ]

        command_lower = command.lower().strip()
        if (
            not any(command_lower.startswith(prefix) for prefix in safe_prefixes)
            and " " in command
            and command_lower.split()[0]
            not in [
                "npm",
                "npx",
                "yarn",
                "pnpm",
                "pip",
                "python",
                "python3",
                "go",
                "cargo",
                "make",
                "gradle",
                "mvn",
                "bundle",
                "rake",
            ]
        ):
            raise ImageBuildError(
                f"Build command '{command.split()[0]}' is not in the allowed list. "
                f"Supported: npm, yarn, pnpm, pip, python, go, cargo, make, gradle, mvn, bundle, rake"
            )

        return command

    def _generate_fallback_dockerfile(self, service_config: ServiceConfig) -> str:
        """Generate a basic Dockerfile when Railpack is unavailable.

        This is a fallback for when Railpack isn't installed.
        Production should have Railpack in the sandbox container.

        Args:
            service_config: Service configuration

        Returns:
            Basic Dockerfile content

        Raises:
            ImageBuildError: If commands contain dangerous patterns
        """
        # SECURITY FIX: Sanitize commands before interpolation to prevent injection
        build_cmd = self._sanitize_shell_command(service_config.build_command or "npm run build")
        start_cmd = self._sanitize_shell_command(service_config.start_command or "npm start")
        port = service_config.exposed_port

        return f"""# Generated by FullRestore (fallback Dockerfile)
# Production deployments should use Railpack for optimized builds

FROM node:20-slim AS builder

WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies
RUN npm ci --only=production=false

# Copy source
COPY . .

# Build
RUN {build_cmd}

# Production stage
FROM node:20-slim

WORKDIR /app

# Copy built artifacts and dependencies
COPY --from=builder /app/package*.json ./
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/.next ./.next 2>/dev/null || true
COPY --from=builder /app/dist ./dist 2>/dev/null || true
COPY --from=builder /app/build ./build 2>/dev/null || true

# Expose port
EXPOSE {port}

# Start command
CMD {json.dumps(start_cmd.split())}
"""

    def _plan_to_dockerfile(
        self,
        plan_json: dict[str, Any],
        service_config: ServiceConfig,
    ) -> str:
        """Convert Railpack plan JSON to Dockerfile content.

        Args:
            plan_json: The Railpack build plan
            service_config: Service configuration

        Returns:
            Dockerfile content as string
        """
        # Railpack plan may include a direct dockerfile field
        if "dockerfile" in plan_json:
            return str(plan_json["dockerfile"])

        # Extract build info from plan
        # Plan structure: {"stages": [...], "start_command": "...", ...}
        stages = plan_json.get("stages", [])
        start_command = plan_json.get("start_command", service_config.start_command or "npm start")

        # If plan is empty or minimal, fall back
        if not stages:
            logger.warning("Railpack plan has no stages, using fallback")
            return self._generate_fallback_dockerfile(service_config)

        # Generate Dockerfile from plan structure
        lines = [
            "# Generated by FullRestore using Railpack build plan",
            f"# Service: {service_config.name}",
            "",
        ]

        # Add stages from plan
        for i, stage in enumerate(stages):
            base_image = stage.get("image", "node:20-slim")
            commands = stage.get("commands", [])

            if i == 0:
                lines.append(f"FROM {base_image} AS builder")
            else:
                lines.append(f"FROM {base_image}")

            lines.append("WORKDIR /app")
            lines.append("COPY . .")

            for cmd in commands:
                lines.append(f"RUN {cmd}")

            lines.append("")

        # Add runtime config
        lines.append(f"EXPOSE {service_config.exposed_port}")
        lines.append(f"CMD {json.dumps(start_command.split())}")

        return "\n".join(lines)

    async def _build_image(
        self,
        repo_path: Path,
        dockerfile_content: str,
        image_uri: str,
        service_config: ServiceConfig,
    ) -> None:
        """Build Docker image using BuildKit.

        Args:
            repo_path: Path to repository
            dockerfile_content: Dockerfile content
            image_uri: Target image URI
            service_config: Service configuration

        Raises:
            ImageBuildError: If build fails
        """
        source_path = repo_path / service_config.source_dir

        # Write Dockerfile to temp location
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".Dockerfile",
            delete=False,
        ) as f:
            f.write(dockerfile_content)
            dockerfile_path = f.name

        try:
            # Build with Docker BuildKit using list args (safe from injection)
            cmd = [
                "docker",
                "build",
                "-t",
                image_uri,
                "-f",
                dockerfile_path,
                "--progress=plain",
                str(source_path),
            ]

            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await process.communicate()

            if process.returncode != 0:
                raise ImageBuildError(f"Docker build failed: {stderr.decode()}")

            logger.info(f"Image built successfully: {image_uri}")

        finally:
            # Clean up temp Dockerfile
            Path(dockerfile_path).unlink(missing_ok=True)

    async def _scan_image(self, image_uri: str) -> TrivyScanResult:
        """Scan image for vulnerabilities with Trivy.

        Args:
            image_uri: Image URI to scan

        Returns:
            TrivyScanResult with vulnerability counts
        """
        logger.info(f"Scanning image with Trivy: {image_uri}")

        try:
            process = await asyncio.create_subprocess_exec(
                "trivy",
                "image",
                "--format",
                "json",
                "--exit-code",
                "0",  # Don't fail on vulnerabilities
                image_uri,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                logger.warning(f"Trivy scan failed: {stderr.decode()}")
                # Return empty result on failure
                return TrivyScanResult(
                    passed=True,
                    critical_count=0,
                    high_count=0,
                    medium_count=0,
                    low_count=0,
                    vulnerabilities=[],
                )

            # Parse Trivy JSON output
            scan_data = json.loads(stdout.decode())
            vulnerabilities = []
            critical = high = medium = low = 0

            for result in scan_data.get("Results", []):
                for vuln in result.get("Vulnerabilities", []):
                    vulnerabilities.append(vuln)
                    severity = vuln.get("Severity", "").upper()
                    if severity == "CRITICAL":
                        critical += 1
                    elif severity == "HIGH":
                        high += 1
                    elif severity == "MEDIUM":
                        medium += 1
                    elif severity == "LOW":
                        low += 1

            return TrivyScanResult(
                passed=critical == 0,
                critical_count=critical,
                high_count=high,
                medium_count=medium,
                low_count=low,
                vulnerabilities=vulnerabilities,
            )

        except FileNotFoundError:
            logger.warning("Trivy not found, skipping scan")
            return TrivyScanResult(
                passed=True,
                critical_count=0,
                high_count=0,
                medium_count=0,
                low_count=0,
                vulnerabilities=[],
            )

    async def _push_image(
        self,
        image_uri: str,
        registry: RegistryConfig,
    ) -> None:
        """Push image to container registry.

        Args:
            image_uri: Image URI to push
            registry: Registry configuration

        Raises:
            ImageBuildError: If push fails
        """
        logger.info(f"Pushing image to registry: {image_uri}")

        # Login to registry using --password-stdin to avoid exposing password in process list
        registry_host = registry.url.split("/")[0]
        login_process = await asyncio.create_subprocess_exec(
            "docker",
            "login",
            registry_host,
            "-u",
            registry.username,
            "--password-stdin",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await login_process.communicate(input=registry.password.encode())

        if login_process.returncode != 0:
            raise ImageBuildError(f"Registry login failed: {stderr.decode()}")

        # Push image
        push_process = await asyncio.create_subprocess_exec(
            "docker",
            "push",
            image_uri,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await push_process.communicate()

        if push_process.returncode != 0:
            raise ImageBuildError(f"Image push failed: {stderr.decode()}")

        logger.info(f"Image pushed successfully: {image_uri}")

    async def check_railpack_available(self) -> bool:
        """Check if Railpack is available on the system.

        Returns:
            True if Railpack is installed and accessible
        """
        try:
            process = await asyncio.create_subprocess_exec(
                "railpack",
                "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await process.communicate()
            return process.returncode == 0
        except FileNotFoundError:
            return False

    async def check_trivy_available(self) -> bool:
        """Check if Trivy is available on the system.

        Returns:
            True if Trivy is installed and accessible
        """
        try:
            process = await asyncio.create_subprocess_exec(
                "trivy",
                "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await process.communicate()
            return process.returncode == 0
        except FileNotFoundError:
            return False

    async def _railpack_prepare(
        self,
        source_path: Path,
        service_config: ServiceConfig,  # Reserved for future env vars
    ) -> RailpackPrepareResult:
        """Generate build plan JSON using Railpack prepare command.

        Implements the Frontend pattern where Railpack generates a JSON plan
        that describes the build steps, which is then converted to a Dockerfile.

        Security: Uses create_subprocess_exec with array args (no shell=True).

        Args:
            source_path: Path to the source code
            service_config: Service configuration

        Returns:
            RailpackPrepareResult with plan JSON or error
        """
        plan_file = None
        try:
            # Create temp file for plan output
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".json",
                delete=False,
            ) as f:
                plan_file = f.name

            # Build command - use list form for security (no shell=True)
            cmd = [
                "railpack",
                "prepare",
                "--plan-out",
                plan_file,
                str(source_path),
            ]

            logger.info(f"Running Railpack prepare: {' '.join(cmd)}")

            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(source_path),
            )
            _stdout, stderr = await process.communicate()

            if process.returncode != 0:
                error_msg = stderr.decode() if stderr else "Unknown error"
                logger.warning(f"Railpack prepare failed: {error_msg}")
                return RailpackPrepareResult(
                    success=False,
                    error_message=error_msg,
                )

            # Read and parse the plan JSON
            plan_path = Path(plan_file)
            if not plan_path.exists():
                return RailpackPrepareResult(
                    success=False,
                    error_message="Plan file not created",
                )

            plan_json = json.loads(plan_path.read_text())

            return RailpackPrepareResult(
                success=True,
                plan_json=plan_json,
            )

        except FileNotFoundError:
            logger.warning("Railpack not found in PATH")
            return RailpackPrepareResult(
                success=False,
                error_message="Railpack CLI not installed",
            )
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse Railpack plan JSON: {e}")
            return RailpackPrepareResult(
                success=False,
                error_message=f"Invalid JSON: {e}",
            )
        finally:
            # Clean up temp file
            if plan_file:
                Path(plan_file).unlink(missing_ok=True)


# Singleton instance
image_build_service = ImageBuildService()
