"""Contract tests for OpenTofu Registry Docs API.

These tests verify that the OpenTofu Registry Docs API is accessible and
returns data in the expected format. They should be run periodically
to detect API changes.

API Documentation: https://api.opentofu.org/
OpenAPI Spec: https://api.opentofu.org/openapi.yml

Note: These tests require network access and may be slow. They are marked
with @pytest.mark.contract so they can be skipped with -m "not contract".
"""

import httpx
import pytest

# OpenTofu Registry Docs API base URL
# See: https://api.opentofu.org/ for API documentation
REGISTRY_BASE = "https://api.opentofu.org"


@pytest.mark.contract
@pytest.mark.asyncio
async def test_digitalocean_provider_info():
    """Verify DigitalOcean provider info endpoint returns valid data."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{REGISTRY_BASE}/registry/docs/providers/digitalocean/digitalocean/index.json")

        assert response.status_code == 200
        data = response.json()

        # Verify response structure per OpenAPI spec (Provider schema)
        assert "addr" in data
        assert "versions" in data
        assert isinstance(data["versions"], list)
        assert len(data["versions"]) > 0

        # Verify version descriptor structure
        first_version = data["versions"][0]
        assert "id" in first_version  # Version number string
        assert "published" in first_version


@pytest.mark.contract
@pytest.mark.asyncio
async def test_digitalocean_provider_version_docs():
    """Verify DigitalOcean provider version endpoint returns docs data."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        # First get provider info to find latest version
        provider_resp = await client.get(
            f"{REGISTRY_BASE}/registry/docs/providers/digitalocean/digitalocean/index.json"
        )
        assert provider_resp.status_code == 200

        # Get first version (latest)
        version = provider_resp.json()["versions"][0]["id"]

        # Get version details with docs
        version_resp = await client.get(
            f"{REGISTRY_BASE}/registry/docs/providers/digitalocean/digitalocean/{version}/index.json"
        )

        assert version_resp.status_code == 200
        data = version_resp.json()

        # Verify ProviderVersion structure
        assert "id" in data
        assert "docs" in data

        # Verify ProviderDocs structure
        docs = data["docs"]
        assert "resources" in docs
        assert "datasources" in docs
        assert isinstance(docs["resources"], list)
        assert isinstance(docs["datasources"], list)

        # Should have some resources listed
        assert len(docs["resources"]) > 0

        # Verify ProviderDocItem structure for first resource
        if docs["resources"]:
            first_resource = docs["resources"][0]
            # ProviderDocItem has: title, name, description, edit_link, subcategory
            assert "title" in first_resource or "name" in first_resource


@pytest.mark.contract
@pytest.mark.asyncio
async def test_aws_provider_info():
    """Verify AWS provider info endpoint returns valid data."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{REGISTRY_BASE}/registry/docs/providers/hashicorp/aws/index.json")

        assert response.status_code == 200
        data = response.json()

        assert "addr" in data
        assert "versions" in data
        assert len(data["versions"]) > 0


@pytest.mark.contract
@pytest.mark.asyncio
async def test_cloudflare_provider_info():
    """Verify Cloudflare provider info endpoint returns valid data."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{REGISTRY_BASE}/registry/docs/providers/cloudflare/cloudflare/index.json")

        assert response.status_code == 200
        data = response.json()

        assert "addr" in data
        assert "versions" in data
        assert len(data["versions"]) > 0


@pytest.mark.contract
@pytest.mark.asyncio
async def test_nonexistent_provider_returns_error():
    """Verify nonexistent provider returns appropriate error."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{REGISTRY_BASE}/registry/docs/providers/nonexistent/nonexistent_provider_xyz/index.json"
        )

        # Should return 404 or similar error
        assert response.status_code >= 400


@pytest.mark.contract
@pytest.mark.asyncio
async def test_provider_list():
    """Verify provider list endpoint returns valid data."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{REGISTRY_BASE}/registry/docs/providers/index.json")

        assert response.status_code == 200
        data = response.json()

        # Verify ProviderList structure
        assert "providers" in data
        assert isinstance(data["providers"], list)
        assert len(data["providers"]) > 0

        # Verify Provider structure in list
        first_provider = data["providers"][0]
        assert "addr" in first_provider
        assert "versions" in first_provider
