"""HCL syntax validator for generated Terraform code.

Validates Terraform HCL syntax at synthesis time to catch errors early,
before expensive sandbox execution.
"""

from __future__ import annotations

import logging
from io import StringIO
from typing import Any

import hcl2

logger = logging.getLogger(__name__)


class HCLValidationError(Exception):
    """Raised when generated HCL is syntactically invalid."""

    def __init__(self, filename: str, content: str, error: str):
        self.filename = filename
        self.content = content
        self.error = error
        super().__init__(f"Invalid HCL in {filename}: {error}")


def validate_hcl(content: str, filename: str = "terraform.tf") -> dict[str, Any]:
    """Validate HCL syntax and return parsed structure.

    Args:
        content: HCL content to validate
        filename: Filename for error messages

    Returns:
        Parsed HCL as dict

    Raises:
        HCLValidationError: If HCL is syntactically invalid
    """
    try:
        # hcl2.load expects a file-like object
        return hcl2.load(StringIO(content))
    except Exception as e:
        logger.error(f"HCL validation failed for {filename}: {e}")
        raise HCLValidationError(filename, content, str(e)) from e


def validate_terraform_output(
    main_tf: str,
    variables_tf: str,
    outputs_tf: str,
    provider_tf: str | None = None,
) -> None:
    """Validate all Terraform files in a TerraformOutput.

    Args:
        main_tf: main.tf content
        variables_tf: variables.tf content
        outputs_tf: outputs.tf content
        provider_tf: Optional provider.tf content

    Raises:
        HCLValidationError: If any file is invalid
    """
    validate_hcl(main_tf, "main.tf")
    validate_hcl(variables_tf, "variables.tf")
    validate_hcl(outputs_tf, "outputs.tf")
    if provider_tf:
        validate_hcl(provider_tf, "provider.tf")


def validate_terraform_output_safe(
    main_tf: str,
    variables_tf: str,
    outputs_tf: str,
    provider_tf: str | None = None,
) -> list[str]:
    """Validate Terraform files and return list of errors (non-throwing).

    Args:
        main_tf: main.tf content
        variables_tf: variables.tf content
        outputs_tf: outputs.tf content
        provider_tf: Optional provider.tf content

    Returns:
        List of validation error messages (empty if valid)
    """
    errors: list[str] = []

    files = [
        ("main.tf", main_tf),
        ("variables.tf", variables_tf),
        ("outputs.tf", outputs_tf),
    ]
    if provider_tf:
        files.append(("provider.tf", provider_tf))

    for filename, content in files:
        try:
            validate_hcl(content, filename)
        except HCLValidationError as e:
            errors.append(f"{filename}: {e.error}")

    return errors
