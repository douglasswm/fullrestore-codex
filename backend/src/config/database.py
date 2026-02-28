"""
Database connection configuration.

Security Note:
This module implements Row Level Security (RLS) support via the app.current_user_id
session variable. All connections MUST set this variable before executing queries
against RLS-protected tables to ensure proper data isolation.
"""

import json
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

import asyncpg

from src.config.settings import get_settings

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None


async def _init_connection(conn: asyncpg.Connection) -> None:
    """Initialize connection with JSON codec for JSONB columns."""
    await conn.set_type_codec(
        "jsonb",
        encoder=json.dumps,
        decoder=json.loads,
        schema="pg_catalog",
    )
    await conn.set_type_codec(
        "json",
        encoder=json.dumps,
        decoder=json.loads,
        schema="pg_catalog",
    )


async def get_async_pool() -> asyncpg.Pool:
    """Get the async database connection pool."""
    global _pool
    if _pool is None:
        settings = get_settings()
        # Parse the database URL to extract connection params
        # Format: postgresql+asyncpg://user:pass@host:port/dbname
        db_url = str(settings.database_url)
        # Remove the +asyncpg part for asyncpg
        if "+asyncpg" in db_url:
            db_url = db_url.replace("+asyncpg", "")

        _pool = await asyncpg.create_pool(
            db_url,
            min_size=2,
            max_size=10,
            init=_init_connection,
        )
    return _pool


async def close_pool() -> None:
    """Close the database connection pool."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


@asynccontextmanager
async def get_db() -> AsyncGenerator[asyncpg.Connection, None]:
    """Get a database connection from the pool.

    Note: For RLS-protected operations, use get_db_for_user() instead.
    This context manager provides an unauthenticated connection suitable
    for public endpoints or internal operations.
    """
    pool = await get_async_pool()
    async with pool.acquire() as conn:
        yield conn


@asynccontextmanager
async def get_db_for_user(user_id: UUID | str) -> AsyncGenerator[asyncpg.Connection, None]:
    """Get a database connection with RLS context set for a specific user.

    This MUST be used for any query against RLS-protected tables.
    The connection will have app.current_user_id set, enabling Row Level Security
    policies to filter data to only what this user can access.

    Args:
        user_id: The UUID of the authenticated user

    Yields:
        Database connection with RLS context set

    Security:
        - Always use this for authenticated user operations
        - Never use get_db() for queries on user-owned data
        - The user_id must come from a verified JWT, never from user input
    """
    pool = await get_async_pool()
    async with pool.acquire() as conn:
        # Set the RLS session variable for this connection
        # This enables Row Level Security policies to filter by user
        user_id_str = str(user_id)
        await conn.execute(
            "SELECT set_config('app.current_user_id', $1, true)",
            user_id_str,
        )
        logger.debug(f"RLS context set for user: {user_id_str[:8]}...")

        try:
            yield conn
        finally:
            # Clear the session variable when done (defensive)
            await conn.execute("SELECT set_config('app.current_user_id', '', true)")


async def validate_rls_context(conn: asyncpg.Connection) -> bool:
    """Validate that RLS context is properly set on a connection.

    Use this in tests or critical paths to ensure RLS is active.

    Args:
        conn: Database connection to validate

    Returns:
        True if app.current_user_id is set and valid

    Raises:
        ValueError: If RLS context is not set (in production)
    """
    settings = get_settings()
    result = await conn.fetchval("SELECT current_setting('app.current_user_id', true)")

    if not result:
        if settings.is_production:
            raise ValueError(
                "RLS context not set on database connection. "
                "This is a security violation - use get_db_for_user() for authenticated queries."
            )
        logger.warning("RLS context not set on connection - this would fail in production")
        return False

    # Validate it's a valid UUID format
    try:
        UUID(result)
        return True
    except ValueError:
        logger.error(f"Invalid UUID in RLS context: {result}")
        return False
