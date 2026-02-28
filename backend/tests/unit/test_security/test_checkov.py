"""
Unit tests for Checkov IaC scanner.
T174 [US - Security Pipeline] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestCheckovScanner:
    """Tests for Checkov Infrastructure-as-Code scanning wrapper."""

    @pytest.fixture
    def sample_terraform_dir(self, tmp_path):
        """Create a sample Terraform directory."""
        tf_file = tmp_path / "main.tf"
        tf_file.write_text('resource "null_resource" "test" {}')
        return str(tmp_path)

    @pytest.mark.asyncio
    async def test_checkov_scanner_exists(self):
        """Verify CheckovScanner class exists."""
        from src.security.checkov import CheckovScanner

        scanner = CheckovScanner()
        assert scanner is not None

    @pytest.mark.asyncio
    async def test_scan_returns_security_result(self, sample_terraform_dir):
        """Scan should return a SecurityResult object."""
        from src.security.base import SecurityResult
        from src.security.checkov import CheckovScanner

        scanner = CheckovScanner()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_output = b'{"passed": 10, "failed": 0, "skipped": 0, "results": {"failed_checks": []}}'
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await scanner.scan(sample_terraform_dir)

            assert isinstance(result, SecurityResult)
            assert result.passed is True

    @pytest.mark.asyncio
    async def test_scan_detects_iac_violations(self, sample_terraform_dir):
        """Scan should detect IaC security violations."""
        from src.security.checkov import CheckovScanner

        scanner = CheckovScanner()

        mock_output = b"""{
            "passed": 5,
            "failed": 2,
            "skipped": 0,
            "results": {
                "failed_checks": [
                    {
                        "check_id": "CKV_AWS_1",
                        "check_name": "Ensure S3 bucket has encryption enabled",
                        "file_path": "/main.tf",
                        "guideline": "https://docs.checkov.io/docs"
                    },
                    {
                        "check_id": "CKV_AWS_2",
                        "check_name": "Ensure S3 bucket has versioning enabled",
                        "file_path": "/main.tf",
                        "guideline": "https://docs.checkov.io/docs"
                    }
                ]
            }
        }"""

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 1  # checkov returns 1 when checks fail
            mock_exec.return_value = mock_process

            result = await scanner.scan(sample_terraform_dir)

            assert result.passed is False
            assert len(result.failed_checks) == 2

    @pytest.mark.asyncio
    async def test_scan_terraform_json(self, tmp_path):
        """Should scan generated Terraform JSON files."""
        from src.security.base import SecurityResult
        from src.security.checkov import CheckovScanner

        scanner = CheckovScanner()

        # Create a Terraform JSON file
        tf_json = tmp_path / "main.tf.json"
        tf_json.write_text('{"resource": {}}')

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_output = b'{"passed": 0, "failed": 0, "skipped": 0, "results": {"failed_checks": []}}'
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await scanner.scan(str(tmp_path))

            assert isinstance(result, SecurityResult)

    @pytest.mark.asyncio
    async def test_violations_block_deployment(self, sample_terraform_dir):
        """IaC violations should block deployment."""
        from src.security.checkov import CheckovScanner

        scanner = CheckovScanner()

        mock_output = b"""{
            "passed": 0,
            "failed": 1,
            "results": {
                "failed_checks": [{"check_id": "CKV_TEST"}]
            }
        }"""

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 1
            mock_exec.return_value = mock_process

            result = await scanner.scan(sample_terraform_dir)

            assert result.should_block is True
