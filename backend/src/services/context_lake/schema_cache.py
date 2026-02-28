"""Schema caching for OpenTofu Registry.

Provides PostgreSQL caching for provider schemas with 24-hour TTL.
Optional Redis support for hot caching can be added later.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from .provider_schemas import ProviderSchema


class SchemaCache:
    """PostgreSQL caching for provider schemas.

    Caches provider schemas in the database with automatic expiration.
    The cache key is (provider, version) and TTL is 24 hours.

    Usage:
        cache = SchemaCache(db_session)
        schema = await cache.get("digitalocean")
        if not schema or schema.expires_at < now:
            schema = await fetch_from_registry()
            await cache.set(schema)
    """

    def __init__(
        self,
        db_session: AsyncSession | None = None,
        redis_client: Any | None = None,
    ) -> None:
        """Initialize with database session.

        Args:
            db_session: Async database session for PostgreSQL (None for in-memory only)
            redis_client: Optional Redis client for hot caching (future)
        """
        self.db_session = db_session
        self.redis = redis_client

    async def get(
        self,
        provider: str,
        version: str | None = None,
    ) -> ProviderSchema | None:
        """Get schema from cache.

        Args:
            provider: Provider name (e.g., "digitalocean")
            version: Optional specific version (latest if not specified)

        Returns:
            ProviderSchema or None if not cached/expired
        """
        # Try Redis first if available (hot cache)
        if self.redis:
            cached = await self._get_from_redis(provider, version)
            if cached:
                return cached

        # Fall back to PostgreSQL
        return await self._get_from_db(provider, version)

    async def set(self, schema: ProviderSchema) -> None:
        """Store schema in cache.

        Args:
            schema: ProviderSchema to cache
        """
        # Store in PostgreSQL (source of truth)
        await self._set_in_db(schema)

        # Also store in Redis if available (hot cache)
        if self.redis:
            await self._set_in_redis(schema)

    async def _get_from_db(
        self,
        provider: str,
        version: str | None = None,
    ) -> ProviderSchema | None:
        """Get schema from PostgreSQL.

        Args:
            provider: Provider name
            version: Optional version

        Returns:
            ProviderSchema or None
        """
        if self.db_session is None:
            return None

        # Import here to avoid circular imports
        from .provider_schemas import ProviderSchema, ResourceSchema

        query = """
            SELECT provider, version, schema_json, fetched_at, expires_at
            FROM provider_schema_cache
            WHERE provider = :provider
        """
        params: dict[str, Any] = {"provider": provider}

        if version:
            query += " AND version = :version"
            params["version"] = version
        else:
            # Get latest by fetched_at
            query += " ORDER BY fetched_at DESC LIMIT 1"

        try:
            result = await self.db_session.execute(text(query), params)
            row = result.fetchone()

            if not row:
                return None

            schema_json = row[2] if isinstance(row[2], dict) else {}

            # Reconstruct ProviderSchema from cached JSON
            resources = {}
            for name, resource_data in schema_json.get("resources", {}).items():
                resources[name] = ResourceSchema(**resource_data)

            data_sources = {}
            for name, ds_data in schema_json.get("data_sources", {}).items():
                data_sources[name] = ResourceSchema(**ds_data)

            return ProviderSchema(
                provider=row[0],
                namespace=schema_json.get("namespace", row[0]),
                version=row[1],
                resources=resources,
                data_sources=data_sources,
                fetched_at=row[3],
                expires_at=row[4],
            )
        except Exception:
            # Table may not exist yet
            return None

    async def _set_in_db(self, schema: ProviderSchema) -> None:
        """Store schema in PostgreSQL with upsert.

        Args:
            schema: ProviderSchema to store
        """
        if self.db_session is None:
            return

        # Serialize resources and data sources
        schema_json = {
            "namespace": schema.namespace,
            "resources": {name: res.model_dump() for name, res in schema.resources.items()},
            "data_sources": {name: ds.model_dump() for name, ds in schema.data_sources.items()},
        }

        # Use upsert (INSERT ... ON CONFLICT UPDATE)
        query = """
            INSERT INTO provider_schema_cache
            (id, provider, version, schema_json, fetched_at, expires_at)
            VALUES (gen_random_uuid(), :provider, :version, :schema_json::jsonb, :fetched_at, :expires_at)
            ON CONFLICT (provider, version)
            DO UPDATE SET
                schema_json = EXCLUDED.schema_json,
                fetched_at = EXCLUDED.fetched_at,
                expires_at = EXCLUDED.expires_at
        """

        try:
            await self.db_session.execute(
                text(query),
                {
                    "provider": schema.provider,
                    "version": schema.version,
                    "schema_json": json.dumps(schema_json),
                    "fetched_at": schema.fetched_at,
                    "expires_at": schema.expires_at,
                },
            )
            await self.db_session.commit()
        except Exception:
            # Table may not exist yet, rollback and continue
            await self.db_session.rollback()

    async def _get_from_redis(
        self,
        provider: str,
        version: str | None = None,
    ) -> ProviderSchema | None:
        """Get schema from Redis hot cache.

        Args:
            provider: Provider name
            version: Optional version

        Returns:
            ProviderSchema or None
        """
        # Key format: "schema:{provider}:{version}" or "schema:{provider}:latest"
        # Implementation depends on Redis client
        # This is a placeholder for future Redis support
        return None

    async def _set_in_redis(self, schema: ProviderSchema) -> None:
        """Store schema in Redis with TTL.

        Args:
            schema: ProviderSchema to store
        """
        # Key format: "schema:{provider}:{version}"
        # TTL from schema.expires_at
        # This is a placeholder for future Redis support
        pass

    async def cleanup_expired(self) -> int:
        """Remove expired schemas from cache.

        Returns:
            Number of deleted entries
        """
        if self.db_session is None:
            return 0

        query = """
            DELETE FROM provider_schema_cache
            WHERE expires_at < :now
        """

        try:
            result = await self.db_session.execute(
                text(query),
                {"now": datetime.now(UTC)},
            )
            await self.db_session.commit()
            return result.rowcount
        except Exception:
            await self.db_session.rollback()
            return 0

    async def invalidate(
        self,
        provider: str,
        version: str | None = None,
    ) -> bool:
        """Invalidate cached schema.

        Args:
            provider: Provider name
            version: Optional version (all versions if not specified)

        Returns:
            True if something was deleted
        """
        if self.db_session is None:
            return False

        query = "DELETE FROM provider_schema_cache WHERE provider = :provider"
        params: dict[str, Any] = {"provider": provider}

        if version:
            query += " AND version = :version"
            params["version"] = version

        try:
            result = await self.db_session.execute(text(query), params)
            await self.db_session.commit()
            return result.rowcount > 0
        except Exception:
            await self.db_session.rollback()
            return False
