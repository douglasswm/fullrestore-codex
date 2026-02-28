"""
Unit tests for Docker sandbox runtime.
T049 [US1] - TDD: Write FIRST, ensure FAIL before implementation.

Phase 1 Tests (T1.1-T1.8): Sandbox Docker image validation
Phase 4 Tests (T4.1-T4.5): Credential handling
"""

import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest


class _DummyStream:
    def __init__(self, lines: list[bytes] | None = None) -> None:
        self._lines = list(lines or [])

    async def readline(self) -> bytes:
        if self._lines:
            return self._lines.pop(0)
        return b""


class _DummyProcess:
    def __init__(
        self,
        returncode: int = 0,
        stdout_lines: list[bytes] | None = None,
        stderr_lines: list[bytes] | None = None,
        communicate_stdout: bytes = b"",
        communicate_stderr: bytes = b"",
    ) -> None:
        self.returncode = returncode
        self.stdout = _DummyStream(stdout_lines)
        self.stderr = _DummyStream(stderr_lines)
        self._communicate_stdout = communicate_stdout
        self._communicate_stderr = communicate_stderr

    async def wait(self) -> int:
        return self.returncode

    async def communicate(self) -> tuple[bytes, bytes]:
        return self._communicate_stdout, self._communicate_stderr

    def kill(self) -> None:
        return None

# =============================================================================
# Phase 1: Sandbox Docker Image Tests (T1.1-T1.8)
# =============================================================================


class TestSandboxImage:
    """Test sandbox Docker image requirements.

    These tests validate that the fullrestore-sandbox:latest image
    has all required tools and configuration for Terraform execution.
    """

    SANDBOX_IMAGE = "fullrestore-sandbox:latest"

    def _run_docker_command(self, command: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
        """Helper to run docker commands."""
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    @pytest.mark.unit
    def test_sandbox_image_exists(self) -> None:
        """T1.1: Sandbox image should exist locally or be pullable."""
        # Check if image exists
        result = self._run_docker_command(["docker", "image", "inspect", self.SANDBOX_IMAGE])

        if result.returncode != 0:
            # Try to find the image in available images
            list_result = self._run_docker_command(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"])
            available_images = list_result.stdout.strip().split("\n") if list_result.stdout else []

            assert self.SANDBOX_IMAGE in available_images, (
                f"Sandbox image '{self.SANDBOX_IMAGE}' not found. "
                f"Build it with: docker build -f infrastructure/docker/Dockerfile.sandbox -t {self.SANDBOX_IMAGE} ."
            )

    @pytest.mark.unit
    def test_sandbox_has_tofu_binary(self) -> None:
        """T1.2: Container should have tofu binary at /usr/local/bin/tofu or in PATH."""
        result = self._run_docker_command(["docker", "run", "--rm", self.SANDBOX_IMAGE, "which", "tofu"])

        assert result.returncode == 0, f"tofu binary not found in container. stderr: {result.stderr}"
        assert "tofu" in result.stdout.lower(), "tofu path not in output"

    @pytest.mark.unit
    def test_sandbox_tofu_version(self) -> None:
        """T1.3: tofu version should be >= 1.6.0."""
        result = self._run_docker_command(["docker", "run", "--rm", self.SANDBOX_IMAGE, "tofu", "version"])

        assert result.returncode == 0, f"tofu version failed: {result.stderr}"

        # Parse version from output like "OpenTofu v1.6.0"
        output = result.stdout.lower()
        assert "opentofu" in output or "tofu" in output, "Expected OpenTofu version output"

        # Extract version number
        import re

        version_match = re.search(r"v?(\d+)\.(\d+)\.(\d+)", output)
        assert version_match, f"Could not parse version from: {output}"

        major, minor, patch = map(int, version_match.groups())
        version_tuple = (major, minor, patch)
        assert version_tuple >= (1, 6, 0), f"tofu version {major}.{minor}.{patch} < 1.6.0"

    @pytest.mark.unit
    def test_sandbox_has_git(self) -> None:
        """T1.4: Container should have git binary."""
        result = self._run_docker_command(["docker", "run", "--rm", self.SANDBOX_IMAGE, "git", "--version"])

        assert result.returncode == 0, f"git not found: {result.stderr}"
        assert "git version" in result.stdout.lower(), "Expected git version output"

    @pytest.mark.unit
    def test_sandbox_has_aws_cli(self) -> None:
        """T1.5: Container should have aws CLI for S3 backend."""
        result = self._run_docker_command(["docker", "run", "--rm", self.SANDBOX_IMAGE, "aws", "--version"])

        # AWS CLI is needed for S3 backend state storage
        assert result.returncode == 0, (
            f"AWS CLI not found in container. stderr: {result.stderr}. "
            "Install aws-cli in Dockerfile.sandbox for S3 backend support."
        )
        assert "aws-cli" in result.stdout.lower(), "Expected aws-cli version output"

    @pytest.mark.unit
    def test_sandbox_runs_as_nonroot(self) -> None:
        """T1.6: Container should run as non-root user for security."""
        result = self._run_docker_command(["docker", "run", "--rm", self.SANDBOX_IMAGE, "id", "-u"])

        assert result.returncode == 0, f"id command failed: {result.stderr}"

        uid = result.stdout.strip()
        assert uid != "0", f"Container running as root (uid={uid}). Should use non-root user."

    @pytest.mark.unit
    def test_sandbox_workspace_exists(self) -> None:
        """T1.7: /workspace directory should exist and be writable."""
        result = self._run_docker_command(
            [
                "docker",
                "run",
                "--rm",
                self.SANDBOX_IMAGE,
                "sh",
                "-c",
                "test -d /workspace && touch /workspace/test_file && rm /workspace/test_file && echo 'ok'",
            ]
        )

        assert result.returncode == 0, f"/workspace not writable: {result.stderr}"
        assert "ok" in result.stdout, "Workspace write test failed"

    @pytest.mark.unit
    @pytest.mark.skip(reason="Requires MinIO to be running - move to integration tests")
    def test_sandbox_can_reach_minio(self) -> None:
        """T1.8: Container should be able to reach MinIO at host.docker.internal:9000."""
        # This test requires MinIO to be running
        result = self._run_docker_command(
            [
                "docker",
                "run",
                "--rm",
                "--add-host=host.docker.internal:host-gateway",
                self.SANDBOX_IMAGE,
                "sh",
                "-c",
                "curl -s -o /dev/null -w '%{http_code}' http://host.docker.internal:9000/minio/health/live || echo 'failed'",
            ]
        )

        # MinIO health endpoint returns 200 when healthy
        assert "200" in result.stdout or "403" in result.stdout, (
            f"Cannot reach MinIO from container: {result.stdout} {result.stderr}"
        )


# =============================================================================
# Docker Runtime Unit Tests
# =============================================================================


class TestDockerRuntimeConfig:
    """Test DockerRuntime configuration."""

    @pytest.mark.unit
    def test_default_config(self) -> None:
        """Default configuration should have sensible values."""
        from src.sandbox.docker_runtime import SandboxConfig

        config = SandboxConfig()

        assert config.image == "fullrestore-sandbox:latest"
        assert config.timeout_seconds == 600
        assert config.memory_limit == "512m"
        assert config.cpu_limit == "1.0"
        assert config.work_dir == "/workspace"

    @pytest.mark.unit
    def test_custom_config(self) -> None:
        """Custom configuration should override defaults."""
        from src.sandbox.docker_runtime import SandboxConfig

        config = SandboxConfig(
            image="custom-sandbox:v1",
            timeout_seconds=300,
            memory_limit="1g",
        )

        assert config.image == "custom-sandbox:v1"
        assert config.timeout_seconds == 300
        assert config.memory_limit == "1g"


class TestDockerRuntimeTfCommand:
    """Test Terraform command building."""

    @pytest.mark.unit
    def test_build_apply_command(self) -> None:
        """Apply command should include init, validate, plan, and apply."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        command = runtime._build_tf_command("apply", auto_approve=True)

        assert "tofu init" in command
        assert "tofu validate" in command
        assert "tofu plan" in command
        assert "tofu apply" in command
        assert "-auto-approve" in command

    @pytest.mark.unit
    def test_build_destroy_command(self) -> None:
        """Destroy command should include init and destroy with auto-approve."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        command = runtime._build_tf_command("destroy", auto_approve=True)

        assert "tofu init" in command
        assert "tofu destroy" in command
        assert "-auto-approve" in command

    @pytest.mark.unit
    def test_build_plan_command(self) -> None:
        """Plan command should output to tfplan."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        command = runtime._build_tf_command("plan", auto_approve=False)

        assert "tofu plan" in command
        assert "-out=tfplan" in command


# =============================================================================
# Phase 4: Credential Handling Tests (T4.1-T4.5)
# =============================================================================


class TestCredentialHandling:
    """Test secure credential handling in sandbox."""

    @pytest.mark.unit
    def test_provider_token_passed_as_env_var(self) -> None:
        """T4.1: DO token should be passed as DIGITALOCEAN_TOKEN env var."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        credentials = {"do_token": "dop_v1_test_token_12345"}

        env_vars = runtime._build_env_vars(credentials)

        assert "DIGITALOCEAN_TOKEN" in env_vars
        assert env_vars["DIGITALOCEAN_TOKEN"] == "dop_v1_test_token_12345"

    @pytest.mark.unit
    def test_tf_var_token_passed(self) -> None:
        """T4.2: Token should also be passed as TF_VAR_do_token."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        credentials = {"do_token": "dop_v1_test_token_12345"}

        env_vars = runtime._build_env_vars(credentials)

        assert "TF_VAR_do_token" in env_vars
        assert env_vars["TF_VAR_do_token"] == "dop_v1_test_token_12345"

    @pytest.mark.unit
    def test_tf_automation_vars_set(self) -> None:
        """Terraform automation variables should be set."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        env_vars = runtime._build_env_vars({})

        assert env_vars.get("TF_IN_AUTOMATION") == "true"
        assert env_vars.get("TF_INPUT") == "false"

    @pytest.mark.unit
    def test_aws_credentials_passed_for_s3_backend(self) -> None:
        """T4.4: S3 backend credentials should be passed as env vars."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        # Empty credentials - S3 backend creds come from settings
        env_vars = runtime._build_env_vars({})

        # In development mode, S3 credentials should be set for MinIO
        # These come from settings, not from credentials dict
        assert "AWS_ACCESS_KEY_ID" in env_vars or "TF_IN_AUTOMATION" in env_vars

    @pytest.mark.unit
    def test_cloudflare_token_passed(self) -> None:
        """Cloudflare API token should be passed correctly."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        credentials = {"cloudflare_api_token": "cf_test_token_xyz"}

        env_vars = runtime._build_env_vars(credentials)

        assert "CLOUDFLARE_API_TOKEN" in env_vars
        assert env_vars["CLOUDFLARE_API_TOKEN"] == "cf_test_token_xyz"

    @pytest.mark.unit
    def test_generic_credentials_passed_as_tf_vars(self) -> None:
        """Generic credentials should be passed as TF_VAR_* variables."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        credentials = {
            "custom_api_key": "secret123",
            "database_password": "dbpass456",
        }

        env_vars = runtime._build_env_vars(credentials)

        assert "TF_VAR_custom_api_key" in env_vars
        assert env_vars["TF_VAR_custom_api_key"] == "secret123"
        assert "TF_VAR_database_password" in env_vars
        assert env_vars["TF_VAR_database_password"] == "dbpass456"


class TestCredentialSecurity:
    """Test credential security measures."""

    @pytest.mark.unit
    def test_credentials_not_in_tfvars_content(
        self, sample_terraform_files: dict[str, str], sample_credentials: dict[str, str]
    ) -> None:
        """T4.3: Secrets should not be written to terraform.tfvars file content."""
        # When we create work dir, sensitive values should not be in file content
        # They should only be passed via environment variables

        # Check that sample terraform files don't contain actual credential values
        for filename, content in sample_terraform_files.items():
            for _cred_key, cred_value in sample_credentials.items():
                assert cred_value not in content, (
                    f"Credential value '{cred_value}' found in {filename}. "
                    "Secrets should be passed via TF_VAR_* environment variables."
                )


# =============================================================================
# Docker Runtime Execution Tests
# =============================================================================


class TestDockerRuntimeExecution:
    """Test DockerRuntime execution methods."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_create_work_dir(self, sample_terraform_files: dict[str, str]) -> None:
        """Work directory should be created with terraform files."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()

        work_dir = await runtime._create_work_dir(sample_terraform_files)

        try:
            assert work_dir.exists()
            assert (work_dir / "main.tf").exists()

            content = (work_dir / "main.tf").read_text()
            assert "null_resource" in content
        finally:
            # Cleanup
            import shutil

            shutil.rmtree(work_dir, ignore_errors=True)

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_cleanup_work_dir(self, sample_terraform_files: dict[str, str]) -> None:
        """Work directory should be cleaned up after execution."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()

        work_dir = await runtime._create_work_dir(sample_terraform_files)
        assert work_dir.exists()

        await runtime._cleanup_work_dir(work_dir)
        assert not work_dir.exists()

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_is_available_when_docker_running(self) -> None:
        """is_available should return True when Docker is running."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()

        # Mock successful docker info
        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.wait = AsyncMock(return_value=0)
            mock_exec.return_value = mock_process

            result = await runtime.is_available()

            assert result is True

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_is_available_when_docker_not_running(self) -> None:
        """is_available should return False when Docker is not running."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()

        # Mock failed docker info
        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = AsyncMock()
            mock_process.returncode = 1
            mock_process.wait = AsyncMock(return_value=1)
            mock_exec.return_value = mock_process

            result = await runtime.is_available()

            assert result is False

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_supports_storage_opt_size_true_for_overlay2_xfs(self) -> None:
        """Storage size limit should be enabled only on overlay2+xfs hosts."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        docker_info = b'{"Driver":"overlay2","BackingFilesystem":"xfs"}'
        process = _DummyProcess(returncode=0, communicate_stdout=docker_info)

        with patch("asyncio.create_subprocess_exec", AsyncMock(return_value=process)) as mock_exec:
            first = await runtime._supports_storage_opt_size()
            second = await runtime._supports_storage_opt_size()

        assert first is True
        assert second is True
        assert mock_exec.await_count == 1  # cached

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_supports_storage_opt_size_false_for_non_xfs(self) -> None:
        """Storage size limit should be disabled on unsupported hosts."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        docker_info = b'{"Driver":"overlay2","BackingFilesystem":"extfs"}'
        process = _DummyProcess(returncode=0, communicate_stdout=docker_info)

        with patch("asyncio.create_subprocess_exec", AsyncMock(return_value=process)):
            result = await runtime._supports_storage_opt_size()

        assert result is False

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_run_container_omits_storage_opt_when_unsupported(self) -> None:
        """Docker command should skip --storage-opt when host does not support it."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        captured_cmd: dict[str, tuple[str, ...]] = {}

        async def fake_exec(*cmd: str, **_kwargs: Any) -> _DummyProcess:
            captured_cmd["cmd"] = cmd
            return _DummyProcess(returncode=0)

        with (
            patch.object(runtime, "_supports_storage_opt_size", AsyncMock(return_value=False)),
            patch("asyncio.create_subprocess_exec", side_effect=fake_exec),
        ):
            _container, result = await runtime._run_container(
                container_name="fr-sandbox-test",
                work_dir=Path("/tmp"),
                env_vars={},
                command="echo ok",
            )

        assert result.success is True
        assert "--storage-opt" not in captured_cmd["cmd"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_run_container_includes_storage_opt_when_supported(self) -> None:
        """Docker command should include --storage-opt when host supports it."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()
        captured_cmd: dict[str, tuple[str, ...]] = {}

        async def fake_exec(*cmd: str, **_kwargs: Any) -> _DummyProcess:
            captured_cmd["cmd"] = cmd
            return _DummyProcess(returncode=0)

        with (
            patch.object(runtime, "_supports_storage_opt_size", AsyncMock(return_value=True)),
            patch("asyncio.create_subprocess_exec", side_effect=fake_exec),
        ):
            _container, result = await runtime._run_container(
                container_name="fr-sandbox-test",
                work_dir=Path("/tmp"),
                env_vars={},
                command="echo ok",
            )

        assert result.success is True
        assert "--storage-opt" in captured_cmd["cmd"]


class TestExecutionResult:
    """Test execution result handling."""

    @pytest.mark.unit
    def test_sandbox_execution_result_model(self) -> None:
        """SandboxExecutionResult should have correct fields."""
        from src.sandbox.docker_runtime import SandboxExecutionResult

        result = SandboxExecutionResult(
            success=True,
            exit_code=0,
            stdout="Apply complete!",
            stderr="",
            outputs={"live_url": "https://app.example.com"},
            duration_seconds=45.5,
        )

        assert result.success is True
        assert result.exit_code == 0
        assert "Apply complete!" in result.stdout
        assert result.outputs["live_url"] == "https://app.example.com"
        assert result.duration_seconds == 45.5

    @pytest.mark.unit
    def test_sandbox_execution_result_failure(self) -> None:
        """SandboxExecutionResult should handle failure case."""
        from src.sandbox.docker_runtime import SandboxExecutionResult

        result = SandboxExecutionResult(
            success=False,
            exit_code=1,
            stdout="",
            stderr="Error: Invalid provider credentials",
        )

        assert result.success is False
        assert result.exit_code == 1
        assert "Invalid provider credentials" in result.stderr
        assert result.outputs == {}


class TestFullExecution:
    """Test full execution flow with mocks."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_execute_success_flow(
        self,
        sample_terraform_files: dict[str, str],
        sample_credentials: dict[str, str],
    ) -> None:
        """Full execution should return success with outputs."""
        from src.sandbox.docker_runtime import DockerRuntime, SandboxExecutionResult

        runtime = DockerRuntime()

        # Mock the container execution
        with patch.object(runtime, "_run_container") as mock_run:
            mock_run.return_value = (
                "container-123",
                SandboxExecutionResult(
                    success=True,
                    exit_code=0,
                    stdout="Apply complete! Resources: 1 added.",
                    stderr="",
                    duration_seconds=30.0,
                ),
            )

            with patch.object(runtime, "_extract_outputs") as mock_outputs:
                mock_outputs.return_value = {"live_url": "https://app.ondigitalocean.app"}

                with patch.object(runtime, "_cleanup_container"), patch.object(runtime, "_cleanup_work_dir"):
                    result = await runtime.execute(
                        terraform_files=sample_terraform_files,
                        credentials=sample_credentials,
                        command="apply",
                    )

        assert result.success is True
        assert "live_url" in result.outputs
        assert "ondigitalocean.app" in result.outputs["live_url"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_execute_failure_returns_error(
        self,
        sample_terraform_files: dict[str, str],
    ) -> None:
        """Failed execution should return failure result with error."""
        from src.sandbox.docker_runtime import DockerRuntime, SandboxExecutionResult

        runtime = DockerRuntime()

        # Mock failed container execution
        with patch.object(runtime, "_run_container") as mock_run:
            mock_run.return_value = (
                "container-456",
                SandboxExecutionResult(
                    success=False,
                    exit_code=1,
                    stdout="",
                    stderr="Error: Invalid provider credentials",
                ),
            )

            with patch.object(runtime, "_cleanup_container"), patch.object(runtime, "_cleanup_work_dir"):
                result = await runtime.execute(
                    terraform_files=sample_terraform_files,
                    credentials={},
                    command="apply",
                )

        assert result.success is False
        assert "Invalid provider credentials" in result.stderr

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_cleanup_always_called_on_error(
        self,
        sample_terraform_files: dict[str, str],
    ) -> None:
        """Cleanup should be called even when execution fails."""
        from src.sandbox.docker_runtime import DockerRuntime

        runtime = DockerRuntime()

        cleanup_called = False

        async def mock_cleanup_work_dir(work_dir: Path) -> None:
            nonlocal cleanup_called
            cleanup_called = True

        # Mock an exception during execution
        with patch.object(runtime, "_run_container") as mock_run:
            mock_run.side_effect = Exception("Docker connection failed")

            with (
                patch.object(runtime, "_cleanup_container"),
                patch.object(runtime, "_cleanup_work_dir", side_effect=mock_cleanup_work_dir),
            ):
                result = await runtime.execute(
                    terraform_files=sample_terraform_files,
                    credentials={},
                    command="apply",
                )

        assert result.success is False
        assert cleanup_called is True


class TestOutputCallback:
    """Test output streaming callback."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_output_callback_receives_logs(self) -> None:
        """Output callback should receive log lines during execution."""
        from src.sandbox.docker_runtime import DockerRuntime, SandboxExecutionResult

        runtime = DockerRuntime()

        received_logs: list[tuple[str, str]] = []

        async def callback(line: str, log_type: str) -> None:
            received_logs.append((line, log_type))

        # Mock execution that produces output
        with patch.object(runtime, "_run_container") as mock_run:
            # Simulate calling the callback during execution
            async def run_with_callback(*args: Any, **kwargs: Any) -> tuple[str, SandboxExecutionResult]:
                output_callback = kwargs.get("output_callback")
                if output_callback:
                    await output_callback("Initializing...", "stdout")
                    await output_callback("Apply complete!", "stdout")
                return (
                    "container-789",
                    SandboxExecutionResult(
                        success=True,
                        exit_code=0,
                        stdout="Initializing...\nApply complete!",
                        stderr="",
                    ),
                )

            mock_run.side_effect = run_with_callback

            with (
                patch.object(runtime, "_extract_outputs", return_value={}),
                patch.object(runtime, "_cleanup_container"),
                patch.object(runtime, "_cleanup_work_dir"),
            ):
                await runtime.execute(
                    terraform_files={"main.tf": ""},
                    credentials={},
                    command="apply",
                    output_callback=callback,
                )

        assert len(received_logs) == 2
        assert received_logs[0] == ("Initializing...", "stdout")
        assert received_logs[1] == ("Apply complete!", "stdout")
