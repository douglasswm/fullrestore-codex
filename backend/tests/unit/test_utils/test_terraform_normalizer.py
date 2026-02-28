"""Unit tests for Terraform file normalization."""

from src.utils.terraform_normalizer import normalize_terraform_files


def test_removes_duplicate_required_providers_from_provider_tf() -> None:
    """When both main.tf and provider.tf define required_providers, provider.tf is cleaned."""
    files = {
        "main.tf": """
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}

resource "digitalocean_app" "app" {}
""",
        "provider.tf": """
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}

provider "digitalocean" {}
""",
    }

    normalized = normalize_terraform_files(files)

    assert "provider.tf" in normalized
    assert "required_providers" not in normalized["provider.tf"]
    assert 'provider "digitalocean"' in normalized["provider.tf"]


def test_drops_provider_tf_when_only_duplicate_required_providers_block() -> None:
    """provider.tf should be dropped if cleanup leaves it empty."""
    files = {
        "main.tf": """
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}
""",
        "provider.tf": """
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}
""",
    }

    normalized = normalize_terraform_files(files)

    assert "provider.tf" not in normalized


def test_keeps_provider_tf_when_main_has_no_required_providers() -> None:
    """provider.tf should be untouched when no duplicate exists."""
    provider_tf = """
terraform {
  required_providers {
    digitalocean = {
      source = "digitalocean/digitalocean"
    }
  }
}

provider "digitalocean" {}
"""
    files = {
        "main.tf": 'resource "digitalocean_app" "app" {}',
        "provider.tf": provider_tf,
    }

    normalized = normalize_terraform_files(files)

    assert normalized["provider.tf"] == provider_tf

