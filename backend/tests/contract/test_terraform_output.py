"""
Contract tests for TerraformOutput and related schemas.
Tests the output models from the Terraform Generation Agent.
"""

from src.models.terraform_output import (
    TerraformGenerationRequest,
    TerraformGenerationResult,
    TerraformOutput,
    TerraformValidationError,
)


class TestTerraformOutput:
    """Test TerraformOutput schema."""

    def test_valid_terraform_output(self) -> None:
        """Valid TerraformOutput should pass validation."""
        output = TerraformOutput(
            main_tf='resource "digitalocean_app" "web" {}',
            variables_tf='variable "do_token" {}',
            outputs_tf='output "app_url" { value = digitalocean_app.web.live_url }',
            provider_tf='provider "digitalocean" {}',
            reasoning="Using App Platform for managed deployment",
            estimated_cost={"digitalocean_app": 12.0},
            resources_created=["digitalocean_app.web"],
            warnings=["No custom domain configured"],
        )

        assert output.main_tf == 'resource "digitalocean_app" "web" {}'
        assert len(output.resources_created) == 1
        assert len(output.warnings) == 1

    def test_terraform_output_to_file_dict(self) -> None:
        """to_file_dict should return filename -> content mapping."""
        output = TerraformOutput(
            main_tf='resource "digitalocean_app" "web" {}',
            variables_tf='variable "do_token" {}',
            outputs_tf='output "app_url" {}',
            provider_tf='provider "digitalocean" {}',
        )

        files = output.to_file_dict()

        assert "main.tf" in files
        assert "variables.tf" in files
        assert "outputs.tf" in files
        assert "provider.tf" in files
        assert len(files) == 4

    def test_terraform_output_to_file_dict_empty_files_excluded(self) -> None:
        """to_file_dict should exclude empty files."""
        output = TerraformOutput(
            main_tf='resource "digitalocean_app" "web" {}',
            variables_tf="",
            outputs_tf="",
            provider_tf="",
        )

        files = output.to_file_dict()

        assert "main.tf" in files
        assert "variables.tf" not in files
        assert "outputs.tf" not in files
        assert "provider.tf" not in files
        assert len(files) == 1

    def test_to_file_dict_deduplicates_required_providers_across_main_and_provider(self) -> None:
        """to_file_dict should clean duplicate required_providers definitions."""
        output = TerraformOutput(
            main_tf="""
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}
resource "digitalocean_app" "web" {}
""",
            provider_tf="""
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}
provider "digitalocean" {}
""",
        )

        files = output.to_file_dict()

        assert "main.tf" in files
        assert "provider.tf" in files
        assert "required_providers" in files["main.tf"]
        assert "required_providers" not in files["provider.tf"]

    def test_terraform_output_total_monthly_cost(self) -> None:
        """total_monthly_cost should sum all resource costs."""
        output = TerraformOutput(
            main_tf="resource {}",
            estimated_cost={
                "digitalocean_app": 12.0,
                "digitalocean_database_cluster": 15.0,
                "digitalocean_spaces_bucket": 5.0,
            },
        )

        assert output.total_monthly_cost == 32.0

    def test_terraform_output_resource_count(self) -> None:
        """resource_count should return number of resources."""
        output = TerraformOutput(
            main_tf="resource {}",
            resources_created=[
                "digitalocean_app.web",
                "digitalocean_database_cluster.db",
                "digitalocean_domain.main",
            ],
        )

        assert output.resource_count == 3


class TestTerraformGenerationResult:
    """Test TerraformGenerationResult schema."""

    def test_terraform_generation_result_success(self) -> None:
        """Successful result should include terraform output."""
        terraform = TerraformOutput(
            main_tf='resource "digitalocean_app" "web" {}',
            resources_created=["digitalocean_app.web"],
        )

        result = TerraformGenerationResult(
            success=True,
            terraform=terraform,
            errors=[],
            model_used="sonnet",
            generation_time_ms=1500,
        )

        assert result.success is True
        assert result.terraform is not None
        assert result.terraform.resource_count == 1
        assert result.generation_time_ms == 1500

    def test_terraform_generation_result_failure(self) -> None:
        """Failed result should include errors and no terraform."""
        result = TerraformGenerationResult(
            success=False,
            terraform=None,
            errors=[
                TerraformValidationError(
                    message="Invalid resource type",
                    file="main.tf",
                    line=5,
                    resource="digitalocean_invalid.web",
                )
            ],
            model_used="sonnet",
            generation_time_ms=800,
        )

        assert result.success is False
        assert result.terraform is None
        assert len(result.errors) == 1
        assert result.errors[0].message == "Invalid resource type"


class TestTerraformValidationError:
    """Test TerraformValidationError schema."""

    def test_terraform_validation_error(self) -> None:
        """Validation error should capture location info."""
        error = TerraformValidationError(
            message="Unknown resource type 'digitalocean_invalid'",
            file="main.tf",
            line=10,
            resource="digitalocean_invalid.web",
        )

        assert error.message == "Unknown resource type 'digitalocean_invalid'"
        assert error.file == "main.tf"
        assert error.line == 10
        assert error.resource == "digitalocean_invalid.web"


class TestTerraformGenerationRequest:
    """Test TerraformGenerationRequest schema."""

    def test_terraform_generation_request(self) -> None:
        """Request should capture all required fields."""
        request = TerraformGenerationRequest(
            provider="digitalocean",
            repo_full_name="user/my-app",
            branch="main",
            user_requirements="Deploy with PostgreSQL",
            model_choice="sonnet",
            scaling_tier="starter",
        )

        assert request.provider == "digitalocean"
        assert request.repo_full_name == "user/my-app"
        assert request.branch == "main"
        assert request.user_requirements == "Deploy with PostgreSQL"

    def test_terraform_generation_request_defaults(self) -> None:
        """Request should have sensible defaults."""
        request = TerraformGenerationRequest(
            provider="aws",
            repo_full_name="user/api",
        )

        assert request.branch == "main"
        assert request.model_choice == "sonnet"
        assert request.scaling_tier == "starter"
        assert request.user_requirements is None
