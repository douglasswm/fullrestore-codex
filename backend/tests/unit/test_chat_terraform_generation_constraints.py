"""Tests for chat Terraform generation safety/target constraints."""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models.terraform_output import TerraformGenerationResult, TerraformOutput


def _result_with_main_tf(main_tf: str) -> TerraformGenerationResult:
    """Build a successful TerraformGenerationResult for tests."""
    return TerraformGenerationResult(
        success=True,
        terraform=TerraformOutput(
            main_tf=main_tf,
            variables_tf="",
            outputs_tf="",
            provider_tf='provider "digitalocean" {}',
        ),
        errors=[],
        model_used="sonnet",
        generation_time_ms=100,
    )


@pytest.mark.asyncio
async def test_generate_terraform_rejects_disallowed_resource_type() -> None:
    """Generation should fail when output violates forbidden resource constraints."""
    os.environ.setdefault("CREDENTIAL_ENCRYPTION_KEY", "0123456789abcdef0123456789abcdef")
    from src.api.chat import _generate_terraform

    context = MagicMock()

    with (
        patch(
            "src.api.chat.run_terraform_agent",
            new_callable=AsyncMock,
            return_value=_result_with_main_tf('resource "digitalocean_droplet" "app" {}'),
        ),
        pytest.raises(RuntimeError, match="contains disallowed resources: digitalocean_droplet"),
    ):
        await _generate_terraform(
            context=context,
            user_requirements="Deploy to App Platform",
            required_resource_types=["digitalocean_app"],
            forbidden_resource_types=["digitalocean_droplet"],
        )


@pytest.mark.asyncio
async def test_generate_terraform_rejects_templatefile_usage() -> None:
    """Generation should fail when using templatefile() external dependency."""
    os.environ.setdefault("CREDENTIAL_ENCRYPTION_KEY", "0123456789abcdef0123456789abcdef")
    from src.api.chat import _generate_terraform

    context = MagicMock()

    with (
        patch(
            "src.api.chat.run_terraform_agent",
            new_callable=AsyncMock,
            return_value=_result_with_main_tf(
                """
resource "digitalocean_droplet" "app" {
  user_data = templatefile("${path.module}/cloud-init.yaml", {})
}
"""
            ),
        ),
        pytest.raises(RuntimeError, match="templatefile\\(\\)"),
    ):
        await _generate_terraform(
            context=context,
            user_requirements="Deploy a droplet",
        )
