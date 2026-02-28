"""Unit tests for HCL validator."""

import pytest

from src.utils.hcl_validator import (
    HCLValidationError,
    validate_hcl,
    validate_terraform_output,
    validate_terraform_output_safe,
)


class TestValidateHCL:
    """Tests for validate_hcl function."""

    def test_valid_resource_block(self) -> None:
        """Valid HCL resource should parse without error."""
        hcl = """
        resource "digitalocean_app" "main" {
          spec {
            name = "test-app"
            region = "nyc1"
          }
        }
        """
        result = validate_hcl(hcl, "main.tf")
        assert "resource" in result
        assert "digitalocean_app" in result["resource"][0]

    def test_valid_variable_block(self) -> None:
        """Valid HCL variable should parse without error."""
        hcl = """
        variable "app_name" {
          description = "Name of the application"
          type        = string
          default     = "my-app"
        }
        """
        result = validate_hcl(hcl, "variables.tf")
        assert "variable" in result

    def test_valid_output_block(self) -> None:
        """Valid HCL output should parse without error."""
        hcl = """
        output "live_url" {
          description = "The live URL"
          value       = digitalocean_app.main.live_url
        }
        """
        result = validate_hcl(hcl, "outputs.tf")
        assert "output" in result

    def test_valid_terraform_block(self) -> None:
        """Valid terraform block should parse without error."""
        hcl = """
        terraform {
          required_version = ">= 1.0"

          required_providers {
            digitalocean = {
              source  = "digitalocean/digitalocean"
              version = "~> 2.0"
            }
          }
        }
        """
        result = validate_hcl(hcl, "main.tf")
        assert "terraform" in result

    def test_invalid_unclosed_string_raises(self) -> None:
        """Unclosed string should raise HCLValidationError."""
        bad_hcl = """
        resource "digitalocean_app" "main" {
          spec {
            name = "unclosed string
          }
        }
        """
        with pytest.raises(HCLValidationError) as exc:
            validate_hcl(bad_hcl, "main.tf")
        assert "main.tf" in str(exc.value)

    def test_invalid_unclosed_brace_raises(self) -> None:
        """Unclosed brace should raise HCLValidationError."""
        bad_hcl = """
        resource "digitalocean_app" "main" {
          spec {
            name = "test"
        """
        with pytest.raises(HCLValidationError) as exc:
            validate_hcl(bad_hcl, "main.tf")
        assert "main.tf" in str(exc.value)

    def test_invalid_syntax_raises(self) -> None:
        """Invalid syntax should raise HCLValidationError."""
        bad_hcl = """
        resource "digitalocean_app" "main" {
          spec {
            name = = "double equals"
          }
        }
        """
        with pytest.raises(HCLValidationError) as exc:
            validate_hcl(bad_hcl, "main.tf")
        assert "main.tf" in str(exc.value)

    def test_error_contains_filename(self) -> None:
        """Error should contain the filename."""
        bad_hcl = "invalid { syntax"
        with pytest.raises(HCLValidationError) as exc:
            validate_hcl(bad_hcl, "custom_file.tf")
        assert "custom_file.tf" in str(exc.value)
        assert exc.value.filename == "custom_file.tf"

    def test_empty_file_is_valid(self) -> None:
        """Empty file should be valid."""
        result = validate_hcl("", "empty.tf")
        assert result == {}


class TestValidateTerraformOutput:
    """Tests for validate_terraform_output function."""

    def test_valid_terraform_output(self) -> None:
        """All valid files should pass validation."""
        main_tf = """
        terraform {
          required_version = ">= 1.0"
        }

        resource "digitalocean_app" "main" {
          spec {
            name = "test"
          }
        }
        """
        variables_tf = """
        variable "app_name" {
          type = string
        }
        """
        outputs_tf = """
        output "url" {
          value = "https://example.com"
        }
        """
        # Should not raise
        validate_terraform_output(main_tf, variables_tf, outputs_tf)

    def test_invalid_main_tf_raises(self) -> None:
        """Invalid main.tf should raise."""
        main_tf = "invalid { syntax"
        variables_tf = 'variable "x" { type = string }'
        outputs_tf = 'output "y" { value = "z" }'

        with pytest.raises(HCLValidationError) as exc:
            validate_terraform_output(main_tf, variables_tf, outputs_tf)
        assert "main.tf" in str(exc.value)

    def test_invalid_variables_tf_raises(self) -> None:
        """Invalid variables.tf should raise."""
        main_tf = 'resource "null_resource" "x" {}'
        variables_tf = "invalid { syntax"
        outputs_tf = 'output "y" { value = "z" }'

        with pytest.raises(HCLValidationError) as exc:
            validate_terraform_output(main_tf, variables_tf, outputs_tf)
        assert "variables.tf" in str(exc.value)

    def test_invalid_outputs_tf_raises(self) -> None:
        """Invalid outputs.tf should raise."""
        main_tf = 'resource "null_resource" "x" {}'
        variables_tf = 'variable "x" { type = string }'
        outputs_tf = "invalid { syntax"

        with pytest.raises(HCLValidationError) as exc:
            validate_terraform_output(main_tf, variables_tf, outputs_tf)
        assert "outputs.tf" in str(exc.value)

    def test_with_provider_tf(self) -> None:
        """Should also validate provider.tf when provided."""
        main_tf = 'resource "null_resource" "x" {}'
        variables_tf = 'variable "x" { type = string }'
        outputs_tf = 'output "y" { value = "z" }'
        provider_tf = 'provider "digitalocean" {}'

        # Should not raise
        validate_terraform_output(main_tf, variables_tf, outputs_tf, provider_tf)

    def test_invalid_provider_tf_raises(self) -> None:
        """Invalid provider.tf should raise."""
        main_tf = 'resource "null_resource" "x" {}'
        variables_tf = 'variable "x" { type = string }'
        outputs_tf = 'output "y" { value = "z" }'
        provider_tf = "invalid { syntax"

        with pytest.raises(HCLValidationError) as exc:
            validate_terraform_output(main_tf, variables_tf, outputs_tf, provider_tf)
        assert "provider.tf" in str(exc.value)


class TestValidateTerraformOutputSafe:
    """Tests for validate_terraform_output_safe function."""

    def test_valid_returns_empty_list(self) -> None:
        """Valid files should return empty error list."""
        main_tf = 'resource "null_resource" "x" {}'
        variables_tf = 'variable "x" { type = string }'
        outputs_tf = 'output "y" { value = "z" }'

        errors = validate_terraform_output_safe(main_tf, variables_tf, outputs_tf)
        assert errors == []

    def test_single_error_returns_list(self) -> None:
        """Single invalid file should return one error."""
        main_tf = "invalid { syntax"
        variables_tf = 'variable "x" { type = string }'
        outputs_tf = 'output "y" { value = "z" }'

        errors = validate_terraform_output_safe(main_tf, variables_tf, outputs_tf)
        assert len(errors) == 1
        assert "main.tf" in errors[0]

    def test_multiple_errors_returns_list(self) -> None:
        """Multiple invalid files should return multiple errors."""
        main_tf = "invalid { syntax"
        variables_tf = "also { invalid"
        outputs_tf = "and { this { too"

        errors = validate_terraform_output_safe(main_tf, variables_tf, outputs_tf)
        assert len(errors) == 3
        assert any("main.tf" in e for e in errors)
        assert any("variables.tf" in e for e in errors)
        assert any("outputs.tf" in e for e in errors)
