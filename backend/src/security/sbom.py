"""
SBOM (Software Bill of Materials) generator using Syft.
T181 [US - Security Pipeline]
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SBOMResult:
    """Result of SBOM generation."""

    success: bool
    """Whether SBOM generation succeeded."""

    sbom: dict[str, Any] = field(default_factory=dict)
    """The generated SBOM in SPDX JSON format."""

    message: str = ""
    """Human-readable status message."""

    error: str | None = None
    """Error message if generation failed."""

    should_block: bool = False
    """SBOM generation should never block deployment."""


class SBOMGenerator:
    """Wrapper for Syft SBOM generator."""

    def __init__(self) -> None:
        """Initialize the SBOM generator."""
        self.command = "syft"

    async def generate(self, path: str) -> SBOMResult:
        """
        Generate an SBOM for a filesystem path.

        Args:
            path: Path to the directory or file to analyze.

        Returns:
            SBOMResult with the generated SBOM.
        """
        return await self._run_syft(["dir:" + path])

    async def generate_for_image(self, image_ref: str) -> SBOMResult:
        """
        Generate an SBOM for a container image.

        Args:
            image_ref: Container image reference (e.g., "myapp:latest").

        Returns:
            SBOMResult with the generated SBOM.
        """
        return await self._run_syft([image_ref])

    async def _run_syft(self, target_args: list[str]) -> SBOMResult:
        """
        Run syft to generate an SBOM.

        Args:
            target_args: Target arguments for syft command.

        Returns:
            SBOMResult with the generated SBOM.
        """
        try:
            # Note: Using create_subprocess_exec (array form) prevents shell injection
            # This is the Python equivalent of Node's execFile vs exec
            proc = await asyncio.create_subprocess_exec(
                self.command,
                *target_args,
                "--output",
                "spdx-json",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await proc.communicate()

            if proc.returncode != 0:
                error_msg = stderr.decode() if stderr else f"syft exited with code {proc.returncode}"
                logger.warning(f"SBOM generation failed: {error_msg}")
                # SBOM failures should NOT block deployment
                return SBOMResult(
                    success=False,
                    message=f"SBOM generation failed: {error_msg}",
                    error=error_msg,
                    should_block=False,
                )

            # Parse SBOM JSON
            try:
                sbom = json.loads(stdout.decode()) if stdout else {}
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse SBOM output: {e}")
                return SBOMResult(
                    success=False,
                    message="Failed to parse SBOM output",
                    error=str(e),
                    should_block=False,
                )

            # Count packages for summary
            packages = sbom.get("packages", [])
            package_count = len(packages)

            return SBOMResult(
                success=True,
                sbom=sbom,
                message=f"SBOM generated with {package_count} packages",
                should_block=False,
            )

        except FileNotFoundError:
            error_msg = "syft command not found - ensure it is installed"
            logger.warning(error_msg)
            # SBOM failures should NOT block deployment
            return SBOMResult(
                success=False,
                message=error_msg,
                error=error_msg,
                should_block=False,
            )
        except Exception as e:
            error_msg = f"Unexpected error during SBOM generation: {e!s}"
            logger.exception(error_msg)
            # SBOM failures should NOT block deployment
            return SBOMResult(
                success=False,
                message=error_msg,
                error=str(e),
                should_block=False,
            )
