"""Terraform output models for AI-generated infrastructure.

This module defines the output format for the Terraform Generation Agent,
replacing the synthesizer-based TerraformOutput with a richer model that
includes AI reasoning and cost estimates.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.utils.terraform_normalizer import normalize_terraform_files


class TerraformOutput(BaseModel):
    """Output from Terraform generation (AI agent).

    Contains the complete Terraform configuration files along with
    metadata from the AI generation process.
    """

    # Core Terraform files
    main_tf: str = Field(
        ...,
        description="Main Terraform configuration with all resources",
    )
    variables_tf: str = Field(
        default="",
        description="Variable declarations",
    )
    outputs_tf: str = Field(
        default="",
        description="Output values (URLs, IPs, etc.)",
    )
    provider_tf: str = Field(
        default="",
        description="Provider configuration block",
    )
    terraform_tfvars: str | None = Field(
        default=None,
        description="Variable values file (optional)",
    )

    # AI generation metadata
    reasoning: str = Field(
        default="",
        description="AI explanation of infrastructure decisions",
    )
    estimated_cost: dict[str, float] = Field(
        default_factory=dict,
        description="Cost breakdown by resource type (USD/month)",
    )
    resources_created: list[str] = Field(
        default_factory=list,
        description="List of resources that will be created",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Warnings or recommendations from generation",
    )

    def to_file_dict(self) -> dict[str, str]:
        """Convert to dictionary of filename -> content.

        Only includes non-empty files.

        Returns:
            Dictionary mapping filename to content
        """
        files: dict[str, str] = {}

        if self.main_tf:
            files["main.tf"] = self.main_tf

        if self.variables_tf:
            files["variables.tf"] = self.variables_tf

        if self.outputs_tf:
            files["outputs.tf"] = self.outputs_tf

        if self.provider_tf:
            files["provider.tf"] = self.provider_tf

        if self.terraform_tfvars:
            files["terraform.tfvars"] = self.terraform_tfvars

        return normalize_terraform_files(files)

    @property
    def total_monthly_cost(self) -> float:
        """Calculate total estimated monthly cost.

        Returns:
            Sum of all resource costs in USD/month
        """
        return sum(self.estimated_cost.values())

    @property
    def resource_count(self) -> int:
        """Count of resources to be created.

        Returns:
            Number of resources
        """
        return len(self.resources_created)


class TerraformGenerationRequest(BaseModel):
    """Request for Terraform generation.

    Passed to the Terraform Generation Agent along with Context Lake data.
    """

    provider: str = Field(
        ...,
        description="Cloud provider (digitalocean, aws, cloudflare)",
    )
    repo_full_name: str = Field(
        ...,
        description="GitHub repo (owner/name)",
    )
    branch: str = Field(
        default="main",
        description="Git branch to deploy",
    )
    user_requirements: str | None = Field(
        default=None,
        description="Natural language requirements from user",
    )
    model_choice: str = Field(
        default="sonnet",
        description="LLM model to use (sonnet or opus)",
    )
    scaling_tier: str = Field(
        default="starter",
        description="Scaling tier (free, starter, basic, professional, production)",
    )


class TerraformValidationError(BaseModel):
    """Error from Terraform validation."""

    message: str = Field(..., description="Error message")
    file: str | None = Field(default=None, description="File with error")
    line: int | None = Field(default=None, description="Line number")
    resource: str | None = Field(default=None, description="Resource with error")


class TerraformGenerationResult(BaseModel):
    """Complete result from Terraform generation.

    Includes the generated Terraform, validation status, and metadata.
    """

    success: bool = Field(..., description="Whether generation succeeded")
    terraform: TerraformOutput | None = Field(
        default=None,
        description="Generated Terraform (if successful)",
    )
    errors: list[TerraformValidationError] = Field(
        default_factory=list,
        description="Validation errors (if any)",
    )
    model_used: str = Field(
        default="sonnet",
        description="LLM model that was used",
    )
    generation_time_ms: int = Field(
        default=0,
        description="Time taken to generate (milliseconds)",
    )
