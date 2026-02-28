"""
Docker sandbox runtime.
T065 [US1] - Isolated execution environment for Terraform.

Security Architecture:
======================
This module executes infrastructure code in isolated Docker containers.
Credentials are passed as environment variables to the container.

Security Considerations:
1. Container runs with dropped capabilities (--cap-drop=ALL)
2. Read-only filesystem with restricted tmpfs
3. Resource limits (memory, CPU, processes, files)
4. Network isolation (bridge mode, can be restricted further)
5. Credentials are ephemeral (container is destroyed after use)

Production Recommendations:
- Use short-lived credentials when possible (e.g., AWS STS AssumeRole)
- Consider HashiCorp Vault for credential injection
- Use signed container images from private registry
- Enable container image scanning in CI/CD
- Consider Firecracker for stronger isolation

Vault Integration Pattern (recommended for production):
```python
# Instead of passing credentials directly, use Vault agent sidecar:
# 1. Run Vault agent as init container to fetch short-lived credentials
# 2. Credentials written to shared tmpfs volume
# 3. Main container reads credentials from volume
# 4. Credentials auto-expire after deployment completes
```
"""

import asyncio
import contextlib
import json
import logging
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.config.settings import get_settings

logger = logging.getLogger(__name__)


class SandboxExecutionResult(BaseModel):
    """Result from sandbox execution."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    outputs: dict[str, Any] = {}
    duration_seconds: float = 0.0


class CredentialConfig(BaseModel):
    """Configuration for credential handling in sandbox.

    Security Note:
    Credentials should be short-lived when possible. For AWS, prefer
    STS AssumeRole with session tokens. For other providers, use
    the shortest TTL supported by the provider API.
    """

    # Maximum age of credentials in seconds (0 = no limit)
    max_age_seconds: int = Field(default=3600, description="Max credential age")
    # Whether to require credential TTL metadata
    require_ttl: bool = Field(default=False, description="Require TTL metadata")


class SandboxConfig(BaseModel):
    """Configuration for sandbox execution."""

    image: str = "fullrestore-sandbox:latest"
    timeout_seconds: int = 600  # 10 minutes
    memory_limit: str = "512m"
    cpu_limit: str = "1.0"
    network: str = "bridge"
    work_dir: str = "/workspace"
    storage_limit: str | None = "10G"  # Container disk limit (requires overlay2+xfs with quota)
    credential_config: CredentialConfig = Field(default_factory=CredentialConfig)


# Type alias for output callback
OutputCallback = Any  # Callable[[str, str], Awaitable[None]] - line, log_type


class DockerRuntime:
    """Docker-based sandbox for isolated Terraform execution."""

    def __init__(self, config: SandboxConfig | None = None) -> None:
        self.config = config or SandboxConfig()
        self.docker_socket = "/var/run/docker.sock"
        self._storage_opt_supported: bool | None = None

    async def _supports_storage_opt_size(self) -> bool:
        """Check whether Docker host supports `--storage-opt size=...`.

        The size option requires overlay2 backed by xfs with project quotas.
        On macOS Docker Desktop and many Linux hosts this is unsupported.
        """
        if not self.config.storage_limit:
            return False

        if self._storage_opt_supported is not None:
            return self._storage_opt_supported

        try:
            process = await asyncio.create_subprocess_exec(
                "docker",
                "info",
                "--format",
                "{{json .}}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await process.communicate()
            if process.returncode != 0:
                logger.info(
                    "Docker info unavailable; disabling storage-opt size",
                    extra={"stderr": stderr.decode("utf-8", errors="replace").strip()[:200]},
                )
                self._storage_opt_supported = False
                return False

            info = json.loads(stdout.decode("utf-8", errors="replace") or "{}")
            driver = str(info.get("Driver", "")).lower()
            backing_filesystem = str(info.get("BackingFilesystem", "")).lower()
            if not backing_filesystem:
                for row in info.get("DriverStatus") or []:
                    if (
                        isinstance(row, list | tuple)
                        and len(row) >= 2
                        and str(row[0]).strip().lower() == "backing filesystem"
                    ):
                        backing_filesystem = str(row[1]).strip().lower()
                        break

            supports = driver == "overlay2" and backing_filesystem == "xfs"
            if not supports:
                logger.info(
                    "Disabling storage-opt size on unsupported Docker host",
                    extra={
                        "driver": driver or "unknown",
                        "backing_filesystem": backing_filesystem or "unknown",
                    },
                )

            self._storage_opt_supported = supports
            return supports
        except Exception as e:
            logger.warning(f"Failed to detect Docker storage-opt support; disabling size limit: {e}")
            self._storage_opt_supported = False
            return False

    async def execute(
        self,
        terraform_files: dict[str, str],
        credentials: dict[str, str],
        command: str = "apply",
        auto_approve: bool = True,
        output_callback: OutputCallback | None = None,
    ) -> SandboxExecutionResult:
        """Execute Terraform in isolated Docker container.

        Args:
            terraform_files: Dict of filename -> content
            credentials: Provider credentials as environment variables
            command: Terraform command (init, plan, apply, destroy)
            auto_approve: Auto-approve for apply/destroy
            output_callback: Optional async callback for streaming output (line, log_type)

        Returns:
            Execution result
        """
        container_id = None
        work_dir = None

        try:
            # Create temporary directory with Terraform files
            work_dir = await self._create_work_dir(terraform_files)

            # Generate container name
            container_name = f"fr-sandbox-{uuid.uuid4().hex[:8]}"

            # Build environment variables
            env_vars = self._build_env_vars(credentials)

            # Build Terraform command
            tf_command = self._build_tf_command(command, auto_approve)

            # Run container
            container_id, result = await self._run_container(
                container_name=container_name,
                work_dir=work_dir,
                env_vars=env_vars,
                command=tf_command,
                output_callback=output_callback,
            )

            # Extract outputs if apply succeeded
            if result.success and command == "apply":
                outputs = await self._extract_outputs(work_dir, env_vars)
                result.outputs = outputs

            return result

        except Exception as e:
            return SandboxExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=str(e),
            )

        finally:
            # Cleanup
            if container_id:
                await self._cleanup_container(container_id)
            if work_dir:
                await self._cleanup_work_dir(work_dir)

    async def _create_work_dir(self, terraform_files: dict[str, str]) -> Path:
        """Create temporary directory with Terraform files.

        Args:
            terraform_files: Dict of filename -> content

        Returns:
            Path to temporary directory
        """
        work_dir = Path(tempfile.mkdtemp(prefix="fr-sandbox-"))

        for filename, content in terraform_files.items():
            file_path = work_dir / filename
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content)

        return work_dir

    def _validate_credentials(self, credentials: dict[str, str]) -> None:
        """Validate credentials before passing to container.

        Security checks:
        1. No credentials with obvious placeholder values
        2. Credential TTL validation if metadata provided
        3. Logging of credential keys (not values) for audit

        Args:
            credentials: Provider credentials

        Raises:
            ValueError: If credentials fail validation
        """
        # Check for placeholder values that should never be used
        placeholder_patterns = [
            "your_",
            "replace_",
            "changeme",
            "xxx",
            "placeholder",
            "<your",
            "${",  # Unexpanded variable
        ]

        for key, value in credentials.items():
            if not value:
                logger.warning(f"Empty credential value for key: {key}")
                continue

            value_lower = value.lower()
            for pattern in placeholder_patterns:
                if pattern in value_lower:
                    raise ValueError(
                        f"Credential '{key}' appears to contain a placeholder value. Please provide actual credentials."
                    )

        # Check for credential TTL metadata if required
        config = self.config.credential_config
        if config.require_ttl:
            ttl_key = "_credential_expires_at"
            if ttl_key in credentials:
                try:
                    expires_at = float(credentials[ttl_key])
                    if time.time() > expires_at:
                        raise ValueError("Credentials have expired")
                except (ValueError, TypeError) as e:
                    raise ValueError("Invalid credential expiration timestamp") from e
            else:
                logger.warning("Credential TTL required but not provided. Consider using short-lived credentials.")

        logger.info(f"Validated credentials with keys: {[k for k in credentials if not k.startswith('_')]}")

    def _build_env_vars(self, credentials: dict[str, str]) -> dict[str, str]:
        """Build environment variables for container.

        Args:
            credentials: Provider credentials

        Returns:
            Environment variables dict
        """
        # Validate credentials before use
        self._validate_credentials(credentials)

        env_vars = {
            "TF_IN_AUTOMATION": "true",
            "TF_INPUT": "false",
        }

        # Add provider credentials (filter out metadata keys)
        cred_keys = [k for k in credentials if not k.startswith("_")]
        logger.info(f"Processing credentials with keys: {cred_keys}")
        for key, value in credentials.items():
            # Skip metadata keys (start with underscore)
            if key.startswith("_"):
                continue

            # Common credential mappings
            if key == "do_token":
                logger.info(f"Setting DIGITALOCEAN_TOKEN (length: {len(value) if value else 0})")
                env_vars["DIGITALOCEAN_TOKEN"] = value
                env_vars["TF_VAR_do_token"] = value
            elif key == "aws_access_key":
                env_vars["AWS_ACCESS_KEY_ID"] = value
            elif key == "aws_secret_key":
                env_vars["AWS_SECRET_ACCESS_KEY"] = value
            elif key == "cloudflare_api_token":
                env_vars["CLOUDFLARE_API_TOKEN"] = value
            else:
                env_vars[f"TF_VAR_{key}"] = value

        # Add S3 state backend credentials (for MinIO/S3 tfstate storage)
        # Use separate env vars to avoid overwriting provider AWS credentials
        settings = get_settings()

        # For development, use host.docker.internal to access MinIO from container
        if settings.is_development and settings.s3_endpoint_url:
            # Replace localhost with host.docker.internal for container access
            endpoint = settings.s3_endpoint_url.replace("localhost", "host.docker.internal").replace(
                "127.0.0.1", "host.docker.internal"
            )
            env_vars["AWS_ENDPOINT_URL"] = endpoint
            # Also set for Terraform/OpenTofu S3 backend
            env_vars["AWS_S3_ENDPOINT"] = endpoint

            # For MinIO, we need to set AWS creds for the S3 backend
            # Only set if not already set by provider credentials
            if "AWS_ACCESS_KEY_ID" not in env_vars:
                env_vars["AWS_ACCESS_KEY_ID"] = settings.s3_access_key
            if "AWS_SECRET_ACCESS_KEY" not in env_vars:
                env_vars["AWS_SECRET_ACCESS_KEY"] = settings.s3_secret_key

        return env_vars

    def _build_tf_command(self, command: str, auto_approve: bool) -> str:
        """Build Terraform command string.

        Args:
            command: Terraform command
            auto_approve: Auto-approve flag

        Returns:
            Full command string
        """
        base_commands = {
            "init": "tofu init -input=false",
            "validate": "tofu validate",
            "plan": "tofu plan -input=false -out=tfplan",
            "apply": "tofu apply -input=false" + (" -auto-approve" if auto_approve else " tfplan"),
            "destroy": "tofu destroy -input=false" + (" -auto-approve" if auto_approve else ""),
            "output": "tofu output -json",
        }

        if command == "apply":
            # Full pipeline: init -> validate -> plan -> apply
            # Validate step catches configuration errors before planning/applying
            return "tofu init -input=false && tofu validate && tofu plan -input=false -out=tfplan && tofu apply -input=false -auto-approve tfplan"
        elif command == "plan":
            # Plan-only pipeline: init -> validate -> plan (no apply)
            # Used by GitOps workflow to show plan in PR comments
            return "tofu init -input=false && tofu validate && tofu plan -input=false -out=tfplan"
        elif command == "destroy":
            return "tofu init -input=false && tofu destroy -input=false -auto-approve"
        else:
            return base_commands.get(command, f"tofu {command}")

    async def _run_container(
        self,
        container_name: str,
        work_dir: Path,
        env_vars: dict[str, str],
        command: str,
        output_callback: OutputCallback | None = None,
    ) -> tuple[str, SandboxExecutionResult]:
        """Run Docker container.

        Args:
            container_name: Container name
            work_dir: Working directory path
            env_vars: Environment variables
            command: Command to run
            output_callback: Optional async callback for streaming output

        Returns:
            Tuple of (container_id, result)
        """
        import time

        start_time = time.time()

        # Build docker run command with security hardening
        docker_cmd = [
            "docker",
            "run",
            "--name",
            container_name,
            "--rm",
            "-v",
            f"{work_dir}:{self.config.work_dir}",
            "-w",
            self.config.work_dir,
            "--memory",
            self.config.memory_limit,
            "--cpus",
            self.config.cpu_limit,
            "--network",
            self.config.network,
            # Security hardening flags
            "--cap-drop=ALL",  # Drop all capabilities
            "--security-opt=no-new-privileges:true",  # Prevent privilege escalation
            "--pids-limit=100",  # Limit process count
            "--ulimit=nofile=1024:1024",  # Limit open files
            "--ulimit=nproc=100:100",  # Limit processes
            "--read-only",  # Read-only filesystem
            "--tmpfs=/tmp:rw,noexec,nosuid,size=100m",  # Writable /tmp with restrictions
        ]

        # Add storage limit only on hosts that support `--storage-opt size=...`
        if self.config.storage_limit and await self._supports_storage_opt_size():
            docker_cmd.extend(["--storage-opt", f"size={self.config.storage_limit}"])

        # Add environment variables
        for key, value in env_vars.items():
            docker_cmd.extend(["-e", f"{key}={value}"])

        # Add image and command
        docker_cmd.extend([self.config.image, "sh", "-c", command])

        # Run container
        try:
            process = await asyncio.create_subprocess_exec(
                *docker_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout_lines: list[str] = []
            stderr_lines: list[str] = []

            async def read_stream(
                stream: asyncio.StreamReader,
                lines: list[str],
                log_type: str,
            ) -> None:
                """Read stream line by line and call callback."""
                while True:
                    line = await stream.readline()
                    if not line:
                        break
                    decoded = line.decode("utf-8", errors="replace").rstrip()
                    lines.append(decoded)
                    if output_callback:
                        try:
                            await output_callback(decoded, log_type)
                        except Exception as e:
                            logger.warning(f"Output callback error: {e}")

            try:
                # Read stdout and stderr concurrently with streaming
                await asyncio.wait_for(
                    asyncio.gather(
                        read_stream(process.stdout, stdout_lines, "stdout"),
                        read_stream(process.stderr, stderr_lines, "stderr"),
                    ),
                    timeout=self.config.timeout_seconds,
                )
                await process.wait()
            except TimeoutError:
                process.kill()
                await process.wait()
                return container_name, SandboxExecutionResult(
                    success=False,
                    exit_code=-1,
                    stdout="\n".join(stdout_lines),
                    stderr="Execution timed out",
                    duration_seconds=self.config.timeout_seconds,
                )

            duration = time.time() - start_time

            return container_name, SandboxExecutionResult(
                success=process.returncode == 0,
                exit_code=process.returncode or 0,
                stdout="\n".join(stdout_lines),
                stderr="\n".join(stderr_lines),
                duration_seconds=duration,
            )

        except Exception as e:
            return container_name, SandboxExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=str(e),
            )

    async def _extract_outputs(self, work_dir: Path, env_vars: dict[str, str]) -> dict[str, Any]:
        """Extract Terraform outputs.

        Args:
            work_dir: Working directory
            env_vars: Environment variables (needed for S3 backend access)

        Returns:
            Terraform outputs dict
        """
        try:
            # Build docker command with environment variables
            docker_cmd = [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{work_dir}:{self.config.work_dir}",
                "-w",
                self.config.work_dir,
                "--network",
                self.config.network,
            ]

            # Add environment variables for S3 backend access
            for key, value in env_vars.items():
                docker_cmd.extend(["-e", f"{key}={value}"])

            docker_cmd.extend([self.config.image, "tofu", "output", "-json"])

            # Run terraform output in a new container
            process = await asyncio.create_subprocess_exec(
                *docker_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await process.communicate()

            if process.returncode == 0:
                outputs_json = json.loads(stdout.decode("utf-8"))
                # Extract values from Terraform output format
                return {key: value.get("value") for key, value in outputs_json.items()}
            else:
                logger.warning(f"Failed to extract outputs: {stderr.decode('utf-8')}")

        except Exception as e:
            logger.warning(f"Error extracting outputs: {e}")

        return {}

    async def _cleanup_container(self, container_id: str) -> None:
        """Stop and remove container.

        Args:
            container_id: Container ID or name
        """
        try:
            # Force remove container
            process = await asyncio.create_subprocess_exec(
                "docker",
                "rm",
                "-f",
                container_id,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await process.wait()
        except Exception:
            pass

    async def _cleanup_work_dir(self, work_dir: Path) -> None:
        """Remove temporary directory.

        Args:
            work_dir: Directory path
        """
        import shutil

        with contextlib.suppress(Exception):
            shutil.rmtree(work_dir)

    async def is_available(self) -> bool:
        """Check if Docker is available.

        Returns:
            True if Docker is running
        """
        try:
            process = await asyncio.create_subprocess_exec(
                "docker",
                "info",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await process.wait()
            return process.returncode == 0
        except Exception:
            return False

    async def pull_image(self) -> bool:
        """Pull the sandbox image.

        Returns:
            True if pull succeeded
        """
        try:
            process = await asyncio.create_subprocess_exec(
                "docker",
                "pull",
                self.config.image,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await process.communicate()
            return process.returncode == 0
        except Exception:
            return False


# Singleton instance
docker_runtime = DockerRuntime()
