"""
Unit tests for Trivy vulnerability scanner.
T173 [US - Security Pipeline] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestTrivyScanner:
    """Tests for Trivy vulnerability scanning wrapper."""

    @pytest.fixture
    def sample_image(self):
        """Create a sample image reference."""
        return "myapp:latest"

    @pytest.fixture
    def sample_path(self, tmp_path):
        """Create a sample filesystem path."""
        return str(tmp_path)

    @pytest.mark.asyncio
    async def test_trivy_scanner_exists(self):
        """Verify TrivyScanner class exists."""
        from src.security.trivy import TrivyScanner

        scanner = TrivyScanner()
        assert scanner is not None

    @pytest.mark.asyncio
    async def test_scan_image_returns_security_result(self, sample_image):
        """Scan should return a SecurityResult object."""
        from src.security.base import SecurityResult
        from src.security.trivy import TrivyScanner

        scanner = TrivyScanner()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(b'{"Results": []}', b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await scanner.scan_image(sample_image)

            assert isinstance(result, SecurityResult)
            assert result.passed is True

    @pytest.mark.asyncio
    async def test_scan_detects_critical_vulnerabilities(self, sample_image):
        """Scan should detect CRITICAL vulnerabilities."""
        from src.security.trivy import TrivyScanner

        scanner = TrivyScanner()

        mock_output = b"""{
            "Results": [{
                "Target": "package.json",
                "Vulnerabilities": [{
                    "VulnerabilityID": "CVE-2023-1234",
                    "Severity": "CRITICAL",
                    "PkgName": "lodash",
                    "InstalledVersion": "4.17.0",
                    "FixedVersion": "4.17.21"
                }]
            }]
        }"""

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await scanner.scan_image(sample_image)

            assert result.passed is False
            assert len(result.vulnerabilities) == 1
            assert result.vulnerabilities[0]["severity"] == "CRITICAL"

    @pytest.mark.asyncio
    async def test_critical_blocks_deployment(self, sample_image):
        """CRITICAL vulnerabilities should block deployment."""
        from src.security.trivy import TrivyScanner

        scanner = TrivyScanner()

        mock_output = b"""{
            "Results": [{
                "Vulnerabilities": [{"Severity": "CRITICAL", "VulnerabilityID": "CVE-TEST"}]
            }]
        }"""

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await scanner.scan_image(sample_image)

            assert result.should_block is True

    @pytest.mark.asyncio
    async def test_scan_filesystem_for_vulnerabilities(self, sample_path):
        """Scan should work on filesystem paths (not just images)."""
        from src.security.base import SecurityResult
        from src.security.trivy import TrivyScanner

        scanner = TrivyScanner()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(b'{"Results": []}', b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await scanner.scan_fs(sample_path)

            assert isinstance(result, SecurityResult)

    @pytest.mark.asyncio
    async def test_filter_by_severity(self, sample_image):
        """Should filter vulnerabilities by severity threshold."""
        from src.security.trivy import TrivyScanner

        scanner = TrivyScanner(severity_threshold="HIGH")

        # Mock output with HIGH and LOW vulnerabilities
        mock_output = b"""{
            "Results": [{
                "Vulnerabilities": [
                    {"Severity": "HIGH", "VulnerabilityID": "CVE-HIGH"},
                    {"Severity": "LOW", "VulnerabilityID": "CVE-LOW"}
                ]
            }]
        }"""

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await scanner.scan_image(sample_image)

            # Only HIGH should trigger block, LOW should be informational
            assert result.passed is False
