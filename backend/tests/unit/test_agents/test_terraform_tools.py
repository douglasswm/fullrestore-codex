"""Unit tests for Terraform tool cost estimation helpers."""

from src.services.agents.terraform_tools import _estimate_digitalocean_cost


class TestEstimateDigitalOceanCost:
    """Regression coverage for DigitalOcean cost estimation shapes."""

    def test_digitalocean_app_service_as_dict(self) -> None:
        """Cost estimation supports `spec.service` represented as a dict."""
        result = _estimate_digitalocean_cost(
            "digitalocean_app",
            {
                "spec": {
                    "service": {
                        "instance_count": 2,
                        "instance_size_slug": "basic-xs",
                    }
                }
            },
        )

        assert result["monthly_cost_usd"] == 20.0

    def test_digitalocean_app_service_as_list(self) -> None:
        """Cost estimation supports legacy `spec.service` list shape."""
        result = _estimate_digitalocean_cost(
            "digitalocean_app",
            {
                "spec": {
                    "service": [
                        {
                            "instance_count": 3,
                            "instance_size_slug": "basic-s",
                        }
                    ]
                }
            },
        )

        assert result["monthly_cost_usd"] == 60.0

    def test_digitalocean_app_invalid_values_fallback_to_defaults(self) -> None:
        """Invalid service values fall back to safe defaults without raising."""
        result = _estimate_digitalocean_cost(
            "digitalocean_app",
            {
                "spec": {
                    "service": {
                        "instance_count": "invalid",
                        "instance_size_slug": None,
                    }
                }
            },
        )

        assert result["monthly_cost_usd"] == 5.0

