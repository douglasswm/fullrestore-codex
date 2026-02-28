"""Tests for SchemaCache with db_session=None (in-memory only mode)."""

import pytest

from src.services.context_lake.schema_cache import SchemaCache


@pytest.fixture
def cache() -> SchemaCache:
    """SchemaCache with no DB session."""
    return SchemaCache(db_session=None)


@pytest.mark.asyncio
async def test_get_returns_none_when_no_db_session(cache: SchemaCache):
    """_get_from_db should return None immediately when db_session is None."""
    result = await cache._get_from_db("digitalocean")
    assert result is None


@pytest.mark.asyncio
async def test_get_returns_none_via_public_api(cache: SchemaCache):
    """Public get() should return None when db_session is None."""
    result = await cache.get("digitalocean")
    assert result is None


@pytest.mark.asyncio
async def test_set_is_noop_when_no_db_session(cache: SchemaCache):
    """_set_in_db should return immediately (no-op) when db_session is None."""
    from unittest.mock import MagicMock

    from src.services.context_lake.provider_schemas import ProviderSchema

    schema = MagicMock(spec=ProviderSchema)
    # Should not raise - just returns
    await cache._set_in_db(schema)


@pytest.mark.asyncio
async def test_cleanup_returns_zero_when_no_db_session(cache: SchemaCache):
    """cleanup_expired should return 0 when db_session is None."""
    result = await cache.cleanup_expired()
    assert result == 0


@pytest.mark.asyncio
async def test_invalidate_returns_false_when_no_db_session(cache: SchemaCache):
    """invalidate should return False when db_session is None."""
    result = await cache.invalidate("digitalocean")
    assert result is False
