"""OpenTofu Registry Docs API schema fetcher with caching.

Fetches provider documentation from the OpenTofu Registry Docs API
(api.opentofu.org/registry/docs/) with PostgreSQL caching and 24-hour TTL.

Note: The Docs API provides resource/datasource names and descriptions,
not full Terraform provider schemas with attribute types. For detailed
attribute schemas, consider using `terraform providers schema -json`
or parsing the markdown documentation.

API Documentation: https://api.opentofu.org/
OpenAPI Spec: https://api.opentofu.org/openapi.yml
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, ClassVar

import httpx
from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from .schema_cache import SchemaCache


class AttributeSchema(BaseModel):
    """Schema for a resource attribute."""

    type: str = Field(..., description="Type: string, number, bool, list, map, set")
    description: str | None = Field(default=None, description="Attribute description")
    required: bool = Field(default=False, description="Whether attribute is required")
    optional: bool = Field(default=True, description="Whether attribute is optional")
    computed: bool = Field(default=False, description="Whether attribute is computed")
    sensitive: bool = Field(default=False, description="Whether attribute is sensitive")


class BlockSchema(BaseModel):
    """Schema for a nested block within a resource."""

    nesting_mode: str = Field(
        default="single",
        description="Nesting mode: single, list, set, map",
    )
    min_items: int = Field(default=0, description="Minimum items required")
    max_items: int | None = Field(default=None, description="Maximum items allowed")
    attributes: dict[str, AttributeSchema] = Field(
        default_factory=dict,
        description="Block attributes",
    )


class ResourceSchema(BaseModel):
    """Schema for a single Terraform resource type."""

    type: str = Field(..., description="Resource type (e.g., digitalocean_droplet)")
    description: str | None = Field(default=None, description="Resource description")
    attributes: dict[str, AttributeSchema] = Field(
        default_factory=dict,
        description="Resource attributes",
    )
    blocks: dict[str, BlockSchema] = Field(
        default_factory=dict,
        description="Nested blocks",
    )


class ProviderSchema(BaseModel):
    """Complete provider schema from OpenTofu Registry."""

    provider: str = Field(..., description="Provider name (e.g., digitalocean)")
    namespace: str = Field(..., description="Provider namespace (e.g., digitalocean)")
    version: str = Field(..., description="Provider version")
    resources: dict[str, ResourceSchema] = Field(
        default_factory=dict,
        description="Resource schemas by type",
    )
    data_sources: dict[str, ResourceSchema] = Field(
        default_factory=dict,
        description="Data source schemas by type",
    )
    fetched_at: datetime = Field(..., description="When schema was fetched")
    expires_at: datetime = Field(..., description="When schema cache expires")


class ProviderSchemaFetcher:
    """Fetches and caches provider documentation from OpenTofu Registry Docs API.

    The fetcher:
    1. Checks cache first (PostgreSQL with 24h TTL)
    2. Falls back to OpenTofu Registry Docs API
    3. Caches successful fetches

    Note: This uses the Docs API which provides resource names and descriptions,
    not full Terraform schemas with attribute types. The ResourceSchema objects
    will have type and description but limited attribute information.

    Usage:
        cache = SchemaCache(db_session)
        fetcher = ProviderSchemaFetcher(cache)
        schema = await fetcher.get_provider_schema("digitalocean")
    """

    # OpenTofu Registry Docs API base URL
    # See: https://api.opentofu.org/ for documentation
    REGISTRY_BASE = "https://api.opentofu.org"
    CACHE_TTL_HOURS = 24

    # Provider namespace mapping (provider -> namespace)
    PROVIDER_NAMESPACES: ClassVar[dict[str, str]] = {
        "digitalocean": "digitalocean",
        "aws": "hashicorp",
        "google": "hashicorp",
        "azurerm": "hashicorp",
        "cloudflare": "cloudflare",
        "kubernetes": "hashicorp",
        "helm": "hashicorp",
        "random": "hashicorp",
        "null": "hashicorp",
        "local": "hashicorp",
        "tls": "hashicorp",
    }

    def __init__(
        self,
        cache: SchemaCache,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        """Initialize with cache and optional HTTP client.

        Args:
            cache: Schema cache for PostgreSQL storage
            http_client: Optional httpx client (creates one if not provided)
        """
        self.cache = cache
        self._client = http_client
        self._owns_client = http_client is None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client

    async def close(self) -> None:
        """Close HTTP client if we own it."""
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    async def get_provider_schema(
        self,
        provider: str,
        version: str | None = None,
    ) -> ProviderSchema:
        """Get provider schema with caching.

        Args:
            provider: Provider name (e.g., "digitalocean")
            version: Optional specific version (latest if not specified)

        Returns:
            ProviderSchema with resources and data sources

        Raises:
            httpx.HTTPError: If registry request fails
            ValueError: If provider not found
        """
        # Try cache first
        cached = await self.cache.get(provider, version)
        if cached and cached.expires_at > datetime.now(UTC):
            return cached

        # Fetch from registry
        namespace = self.PROVIDER_NAMESPACES.get(provider, provider)

        # Get latest version if not specified
        if not version:
            version = await self._get_latest_version(namespace, provider)

        # Fetch schema
        schema = await self._fetch_schema(namespace, provider, version)

        # Cache it
        await self.cache.set(schema)

        return schema

    async def get_resource_schema(
        self,
        provider: str,
        resource_type: str,
    ) -> ResourceSchema | None:
        """Get schema for a specific resource type.

        Args:
            provider: Provider name
            resource_type: Full resource type (e.g., "digitalocean_droplet")

        Returns:
            ResourceSchema or None if not found
        """
        schema = await self.get_provider_schema(provider)
        return schema.resources.get(resource_type)

    async def list_resources(self, provider: str) -> list[str]:
        """List all available resource types for a provider.

        Args:
            provider: Provider name

        Returns:
            List of resource type names
        """
        schema = await self.get_provider_schema(provider)
        return list(schema.resources.keys())

    async def _get_latest_version(
        self,
        namespace: str,
        provider: str,
    ) -> str:
        """Get the latest version of a provider from the registry.

        Uses the Docs API endpoint:
        /registry/docs/providers/{namespace}/{name}/index.json

        Args:
            namespace: Provider namespace
            provider: Provider name

        Returns:
            Latest version string (with 'v' prefix as returned by API)

        Raises:
            ValueError: If no versions found
        """
        client = await self._get_client()
        url = f"{self.REGISTRY_BASE}/registry/docs/providers/{namespace}/{provider}/index.json"

        response = await client.get(url)
        response.raise_for_status()

        data = response.json()
        versions = data.get("versions", [])

        if not versions:
            raise ValueError(f"No versions found for provider {namespace}/{provider}")

        # Return the latest version's id (first in list, sorted by registry)
        # The Docs API returns versions as ProviderVersionDescriptor with 'id' field
        return versions[0]["id"]

    async def _fetch_schema(
        self,
        namespace: str,
        provider: str,
        version: str,
    ) -> ProviderSchema:
        """Fetch provider documentation from OpenTofu Registry Docs API.

        Uses the Docs API endpoint:
        /registry/docs/providers/{namespace}/{name}/{version}/index.json

        Note: The Docs API returns resource names and descriptions, not full
        Terraform schemas with attribute types. ResourceSchema objects will
        have type and description but no detailed attribute information.

        Args:
            namespace: Provider namespace
            provider: Provider name
            version: Provider version (with 'v' prefix, e.g., 'v2.34.1')

        Returns:
            ProviderSchema with resources and data sources (names/descriptions only)
        """
        client = await self._get_client()
        url = f"{self.REGISTRY_BASE}/registry/docs/providers/{namespace}/{provider}/{version}/index.json"

        response = await client.get(url)
        response.raise_for_status()

        data = response.json()

        # Parse resources from ProviderVersion.docs structure
        resources = {}
        data_sources = {}

        docs = data.get("docs", {})

        # Parse resources (ProviderDocItem array)
        for doc_item in docs.get("resources", []):
            name = doc_item.get("name") or doc_item.get("title", "")
            if name:
                # Construct full resource type name (e.g., digitalocean_droplet)
                resource_type = f"{provider}_{name}" if not name.startswith(provider) else name
                resources[resource_type] = self._parse_doc_item(resource_type, doc_item)

        # Parse data sources (ProviderDocItem array)
        for doc_item in docs.get("datasources", []):
            name = doc_item.get("name") or doc_item.get("title", "")
            if name:
                # Construct full data source type name
                ds_type = f"{provider}_{name}" if not name.startswith(provider) else name
                data_sources[ds_type] = self._parse_doc_item(ds_type, doc_item)

        now = datetime.now(UTC)

        return ProviderSchema(
            provider=provider,
            namespace=namespace,
            version=version,
            resources=resources,
            data_sources=data_sources,
            fetched_at=now,
            expires_at=now + timedelta(hours=self.CACHE_TTL_HOURS),
        )

    def _parse_doc_item(
        self,
        resource_type: str,
        doc_item: dict[str, Any],
    ) -> ResourceSchema:
        """Parse a resource from Docs API ProviderDocItem format.

        The Docs API provides metadata about resources, not full schemas:
        - title: Display title
        - name: Resource name (without provider prefix)
        - description: Brief description
        - edit_link: Link to edit the documentation
        - subcategory: Category grouping

        Args:
            resource_type: Full resource type name (e.g., digitalocean_droplet)
            doc_item: ProviderDocItem from Docs API

        Returns:
            ResourceSchema with type and description (no detailed attributes)
        """
        return ResourceSchema(
            type=resource_type,
            description=doc_item.get("description"),
            attributes={},  # Docs API doesn't provide attribute details
            blocks={},  # Docs API doesn't provide block details
        )

    def _parse_resource_schema(
        self,
        name: str,
        schema_data: dict[str, Any],
    ) -> ResourceSchema:
        """Parse a resource schema from full Terraform schema format.

        Note: This method is preserved for future use with full schema data
        (e.g., from `terraform providers schema -json`), but the Docs API
        does not provide this level of detail.

        Args:
            name: Resource type name
            schema_data: Raw schema data with block/attributes structure

        Returns:
            ResourceSchema with attributes and blocks
        """
        attributes: dict[str, AttributeSchema] = {}
        blocks: dict[str, BlockSchema] = {}

        block_data = schema_data.get("block", {})

        # Parse attributes
        for attr_name, attr_data in block_data.get("attributes", {}).items():
            attributes[attr_name] = AttributeSchema(
                type=self._parse_type(attr_data.get("type", "string")),
                description=attr_data.get("description"),
                required=attr_data.get("required", False),
                optional=attr_data.get("optional", True),
                computed=attr_data.get("computed", False),
                sensitive=attr_data.get("sensitive", False),
            )

        # Parse nested blocks
        for block_name, block_info in block_data.get("block_types", {}).items():
            block_attrs: dict[str, AttributeSchema] = {}
            inner_block = block_info.get("block", {})

            for attr_name, attr_data in inner_block.get("attributes", {}).items():
                block_attrs[attr_name] = AttributeSchema(
                    type=self._parse_type(attr_data.get("type", "string")),
                    description=attr_data.get("description"),
                    required=attr_data.get("required", False),
                    optional=attr_data.get("optional", True),
                    computed=attr_data.get("computed", False),
                    sensitive=attr_data.get("sensitive", False),
                )

            blocks[block_name] = BlockSchema(
                nesting_mode=block_info.get("nesting_mode", "single"),
                min_items=block_info.get("min_items", 0),
                max_items=block_info.get("max_items"),
                attributes=block_attrs,
            )

        return ResourceSchema(
            type=name,
            description=block_data.get("description"),
            attributes=attributes,
            blocks=blocks,
        )

    def _parse_type(self, type_data: Any) -> str:
        """Parse Terraform type into simple string.

        Terraform types can be strings or nested structures like
        ["list", "string"]. This simplifies them to a readable format.

        Note: This method is preserved for future use with full schema data
        (e.g., from `terraform providers schema -json`), but the Docs API
        does not provide type information.

        Args:
            type_data: Raw type data from schema

        Returns:
            Simple type string
        """
        if isinstance(type_data, str):
            return type_data
        if isinstance(type_data, list) and type_data:
            # Handle ["list", "string"] -> "list(string)"
            if len(type_data) == 2:
                return f"{type_data[0]}({type_data[1]})"
            return type_data[0]
        return "string"
