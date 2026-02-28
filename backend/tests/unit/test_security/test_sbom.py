"""
Unit tests for SBOM (Software Bill of Materials) generator using Syft.
T176 [US - Security Pipeline] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestSBOMGenerator:
    """Tests for SBOM generation using Syft wrapper."""

    @pytest.fixture
    def sample_path(self, tmp_path):
        """Create a sample project path."""
        # Create a package.json to simulate a Node.js project
        pkg_json = tmp_path / "package.json"
        pkg_json.write_text('{"name": "test-app", "version": "1.0.0"}')
        return str(tmp_path)

    @pytest.mark.asyncio
    async def test_sbom_generator_exists(self):
        """Verify SBOMGenerator class exists."""
        from src.security.sbom import SBOMGenerator

        generator = SBOMGenerator()
        assert generator is not None

    @pytest.mark.asyncio
    async def test_generate_returns_sbom_result(self, sample_path):
        """Generate should return an SBOMResult object."""
        from src.security.sbom import SBOMGenerator, SBOMResult

        generator = SBOMGenerator()

        mock_sbom = {"spdxVersion": "SPDX-2.3", "SPDXID": "SPDXRef-DOCUMENT", "name": "test-app", "packages": []}

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            import json

            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(json.dumps(mock_sbom).encode(), b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await generator.generate(sample_path)

            assert isinstance(result, SBOMResult)
            assert result.success is True
            assert result.sbom is not None

    @pytest.mark.asyncio
    async def test_generate_spdx_format(self, sample_path):
        """Generated SBOM should be in SPDX JSON format."""
        from src.security.sbom import SBOMGenerator

        generator = SBOMGenerator()

        mock_sbom = {
            "spdxVersion": "SPDX-2.3",
            "SPDXID": "SPDXRef-DOCUMENT",
            "name": "test-project",
            "creationInfo": {"created": "2024-01-01T00:00:00Z", "creators": ["Tool: syft"]},
            "packages": [{"SPDXID": "SPDXRef-Package-npm-lodash", "name": "lodash", "versionInfo": "4.17.21"}],
        }

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            import json

            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(json.dumps(mock_sbom).encode(), b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await generator.generate(sample_path)

            assert "spdxVersion" in result.sbom
            assert result.sbom["spdxVersion"].startswith("SPDX")

    @pytest.mark.asyncio
    async def test_generate_includes_packages(self, sample_path):
        """Generated SBOM should include detected packages."""
        from src.security.sbom import SBOMGenerator

        generator = SBOMGenerator()

        mock_sbom = {
            "spdxVersion": "SPDX-2.3",
            "SPDXID": "SPDXRef-DOCUMENT",
            "packages": [
                {
                    "SPDXID": "SPDXRef-Package-npm-express",
                    "name": "express",
                    "versionInfo": "4.18.2",
                    "supplier": "NOASSERTION",
                },
                {
                    "SPDXID": "SPDXRef-Package-npm-lodash",
                    "name": "lodash",
                    "versionInfo": "4.17.21",
                    "supplier": "NOASSERTION",
                },
            ],
        }

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            import json

            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(json.dumps(mock_sbom).encode(), b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await generator.generate(sample_path)

            assert "packages" in result.sbom
            assert len(result.sbom["packages"]) == 2

    @pytest.mark.asyncio
    async def test_handles_syft_error(self, sample_path):
        """Should handle Syft command errors gracefully."""
        from src.security.sbom import SBOMGenerator

        generator = SBOMGenerator()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(b"", b"syft not found"))
            mock_process.returncode = 127
            mock_exec.return_value = mock_process

            result = await generator.generate(sample_path)

            assert result.success is False
            assert result.error is not None or "error" in result.message.lower()

    @pytest.mark.asyncio
    async def test_generate_for_container_image(self):
        """Should generate SBOM for container images."""
        from src.security.sbom import SBOMGenerator, SBOMResult

        generator = SBOMGenerator()

        mock_sbom = {"spdxVersion": "SPDX-2.3", "SPDXID": "SPDXRef-DOCUMENT", "name": "myapp:latest", "packages": []}

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            import json

            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(json.dumps(mock_sbom).encode(), b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await generator.generate_for_image("myapp:latest")

            assert isinstance(result, SBOMResult)
            assert result.success is True

    @pytest.mark.asyncio
    async def test_sbom_is_non_blocking(self, sample_path):
        """SBOM generation should never block deployment (always succeeds or returns empty)."""
        from src.security.sbom import SBOMGenerator

        generator = SBOMGenerator()

        # Even on error, should_block should be False
        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(b"", b"error"))
            mock_process.returncode = 1
            mock_exec.return_value = mock_process

            result = await generator.generate(sample_path)

            # SBOM generation failures should NOT block deployment
            assert result.should_block is False
