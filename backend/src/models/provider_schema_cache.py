"""Database model for provider schema cache.

Stores cached provider schemas from OpenTofu Registry with
automatic expiration via TTL.

This module defines the schema for the provider_schema_cache table.
The actual table is created via Alembic migration.

Schema:
- id: UUID primary key
- provider: Provider name (e.g., "digitalocean")
- version: Provider version (e.g., "2.34.0")
- schema_json: Full schema as JSONB
- fetched_at: When schema was fetched
- expires_at: When cache entry expires (24h TTL)

Indexes:
- idx_provider_schema_cache_provider: Provider name for lookups
- idx_provider_schema_cache_expires: Expires_at for cleanup
- idx_provider_schema_cache_unique: Unique (provider, version) for upsert
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class ProviderSchemaCacheRecord(BaseModel):
    """Pydantic model for provider schema cache records.

    Used for serialization/deserialization of database records.
    The actual table schema is defined in the Alembic migration.
    """

    id: UUID = Field(..., description="Record UUID")
    provider: str = Field(..., max_length=64, description="Provider name")
    version: str = Field(..., max_length=32, description="Provider version")
    schema_json: dict[str, Any] = Field(..., description="Full schema as JSON")
    fetched_at: datetime = Field(..., description="When schema was fetched")
    expires_at: datetime = Field(..., description="When cache entry expires")

    model_config = {"from_attributes": True}

    def __repr__(self) -> str:
        """String representation."""
        return f"<ProviderSchemaCache({self.provider}@{self.version})>"


# SQL for creating the table (also in Alembic migration)
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS provider_schema_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider VARCHAR(64) NOT NULL,
    version VARCHAR(32) NOT NULL,
    schema_json JSONB NOT NULL,
    fetched_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_provider_schema_cache_provider
    ON provider_schema_cache (provider);

CREATE INDEX IF NOT EXISTS idx_provider_schema_cache_expires
    ON provider_schema_cache (expires_at);

CREATE UNIQUE INDEX IF NOT EXISTS idx_provider_schema_cache_unique
    ON provider_schema_cache (provider, version);
"""
