"""
Unit tests for Gitleaks secret scanner.
T172 [US - Security Pipeline] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestGitleaksScanner:
    """Tests for Gitleaks secret detection wrapper."""

    @pytest.fixture
    def sample_repo_path(self, tmp_path):
        """Create a temporary repository path."""
        return str(tmp_path)

    @pytest.mark.asyncio
    async def test_gitleaks_scanner_exists(self):
        """Verify GitleaksScanner class exists."""
        from src.security.gitleaks import GitleaksScanner

        scanner = GitleaksScanner()
        assert scanner is not None

    @pytest.mark.asyncio
    async def test_scan_returns_security_result(self, sample_repo_path):
        """Scan should return a SecurityResult object."""
        from src.security.base import SecurityResult
        from src.security.gitleaks import GitleaksScanner

        scanner = GitleaksScanner()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            # Mock successful scan with no secrets
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(b"[]", b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await scanner.scan(sample_repo_path)

            assert isinstance(result, SecurityResult)
            assert result.passed is True
            assert len(result.findings) == 0

    @pytest.mark.asyncio
    async def test_scan_detects_secrets(self, sample_repo_path):
        """Scan should detect secrets and report them."""
        from src.security.gitleaks import GitleaksScanner

        scanner = GitleaksScanner()

        # Mock gitleaks output with a finding
        mock_output = b"""[{
            "RuleID": "aws-access-key-id",
            "File": "config.py",
            "Secret": "AKIAIOSFODNN7EXAMPLE",
            "Line": 10,
            "Description": "AWS Access Key ID"
        }]"""

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 1  # gitleaks returns 1 when secrets found
            mock_exec.return_value = mock_process

            result = await scanner.scan(sample_repo_path)

            assert result.passed is False
            assert len(result.findings) == 1
            assert result.findings[0]["rule_id"] == "aws-access-key-id"

    @pytest.mark.asyncio
    async def test_scan_blocks_on_secrets(self, sample_repo_path):
        """Deployment should be blocked when secrets are found."""
        from src.security.gitleaks import GitleaksScanner

        scanner = GitleaksScanner()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(b'[{"RuleID": "test"}]', b""))
            mock_process.returncode = 1
            mock_exec.return_value = mock_process

            result = await scanner.scan(sample_repo_path)

            # Secrets should block deployment
            assert result.passed is False
            assert result.should_block is True

    @pytest.mark.asyncio
    async def test_scan_handles_command_error(self, sample_repo_path):
        """Scan should handle gitleaks command errors gracefully."""
        from src.security.gitleaks import GitleaksScanner

        scanner = GitleaksScanner()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(b"", b"gitleaks not found"))
            mock_process.returncode = 127
            mock_exec.return_value = mock_process

            result = await scanner.scan(sample_repo_path)

            # Should fail gracefully
            assert result.passed is False
            assert "error" in result.message.lower() or result.error is not None
