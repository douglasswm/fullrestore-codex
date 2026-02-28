"""
Shared test fixtures for FullRestore backend tests.
"""

import os
from collections.abc import Generator
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def mock_settings() -> Generator[None, None, None]:
    """Mock settings to avoid loading .env file during tests."""
    env_vars = {
        "ENVIRONMENT": "development",
        "DEBUG": "true",
        "DATABASE_URL": "postgresql+asyncpg://test:test@localhost:5432/test",
        "REDIS_URL": "redis://localhost:6379/0",
        "S3_ENDPOINT_URL": "http://localhost:9000",
        "S3_ACCESS_KEY": "minioadmin",
        "S3_SECRET_KEY": "minioadmin",
        "JWT_SECRET_KEY": "test-secret-key-that-is-32-bytes!",
        "CREDENTIAL_ENCRYPTION_KEY": "test-encryption-key-32-bytes!!!!",
        "ANTHROPIC_API_KEY": "test-anthropic-key",
        "GITHUB_CLIENT_ID": "test-client-id",
        "GITHUB_CLIENT_SECRET": "test-client-secret",
    }
    with patch.dict(os.environ, env_vars, clear=False):
        # Clear the settings cache to ensure fresh settings
        from src.config.settings import get_settings

        get_settings.cache_clear()
        yield
        get_settings.cache_clear()


@pytest.fixture
def sample_terraform_files() -> dict[str, str]:
    """Sample Terraform files for testing."""
    return {
        "main.tf": """
terraform {
  required_providers {
    null = {
      source  = "hashicorp/null"
      version = "~> 3.0"
    }
  }
}

resource "null_resource" "test" {
  triggers = {
    always_run = timestamp()
  }
}

output "test_output" {
  value = "hello-world"
}
""",
    }


@pytest.fixture
def sample_do_terraform_files() -> dict[str, str]:
    """Sample DigitalOcean Terraform files for testing."""
    return {
        "main.tf": """
terraform {
  required_providers {
    digitalocean = {
      source  = "digitalocean/digitalocean"
      version = "~> 2.0"
    }
  }
}

variable "do_token" {
  type        = string
  description = "DigitalOcean API token"
  sensitive   = true
}

provider "digitalocean" {
  token = var.do_token
}

output "live_url" {
  value = "https://test-app.ondigitalocean.app"
}
""",
    }


@pytest.fixture
def sample_credentials() -> dict[str, str]:
    """Sample provider credentials for testing."""
    return {
        "do_token": "dop_v1_test_token_12345",
    }
