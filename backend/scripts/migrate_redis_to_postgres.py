#!/usr/bin/env python
"""One-time migration script: Redis deployments → PostgreSQL.

Run with: python -m scripts.migrate_redis_to_postgres
"""

import asyncio
import json
import logging
from uuid import UUID

import redis.asyncio as aioredis

from src.config.database import get_db
from src.config.settings import get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def migrate() -> None:
    """Migrate deployment data from Redis to PostgreSQL."""
    settings = get_settings()
    redis_client = aioredis.from_url(str(settings.redis_url))

    # Find all deployment keys
    # Use scan_iter to avoid blocking Redis with KEYS command
    keys: list[bytes] = []
    async for key in redis_client.scan_iter("deployment:*"):
        keys.append(key)
    logger.info(f"Found {len(keys)} deployments in Redis")

    migrated = 0
    skipped = 0
    errors = 0

    async with get_db() as conn:
        # Use transaction for atomicity - rollback all on failure
        async with conn.transaction():
            for key in keys:
                try:
                    data = await redis_client.get(key)
                    if not data:
                        continue

                    deployment = json.loads(data)
                    deployment_id = key.decode().replace("deployment:", "")

                    # Check if already exists in Postgres
                    existing = await conn.fetchrow(
                        "SELECT id FROM deployments WHERE id = $1",
                        UUID(deployment_id),
                    )

                    if existing:
                        skipped += 1
                        continue

                    # Parse repository_id if present (may be string or None)
                    repo_id = deployment.get("repository_id")
                    if repo_id and isinstance(repo_id, str):
                        try:
                            repo_id = UUID(repo_id)
                        except ValueError:
                            repo_id = None

                    # Insert into PostgreSQL
                    await conn.execute(
                        """
                        INSERT INTO deployments (
                            id, user_id, repository_id, provider, status,
                            deployment_intent, terraform_state_key, live_url,
                            error_message, created_at, updated_at
                        )
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                        ON CONFLICT (id) DO NOTHING
                        """,
                        UUID(deployment_id),
                        UUID(deployment["user_id"]),
                        repo_id,  # Properly parsed UUID or None
                        deployment.get("provider", "digitalocean"),
                        deployment.get("status", "pending"),
                        deployment.get("deployment_intent", {}),
                        deployment.get("terraform_state_key"),
                        deployment.get("live_url"),
                        deployment.get("error_message"),
                        deployment.get("created_at"),
                        deployment.get("updated_at"),
                    )

                    migrated += 1
                    logger.info(f"Migrated deployment {deployment_id}")

                except Exception as e:
                    errors += 1
                    logger.error(f"Failed to migrate {key}: {e}")
                    # Re-raise to trigger transaction rollback
                    raise

    # Clean up Redis after successful migration
    if errors == 0:
        logger.info("Cleaning up Redis deployment keys...")
        deleted_deployment_keys = 0
        for key in keys:
            await redis_client.delete(key)
            deleted_deployment_keys += 1

        # Also clean up user deployment lists (use scan_iter, not blocking KEYS)
        deleted_user_keys = 0
        async for key in redis_client.scan_iter("user:deployments:*"):
            await redis_client.delete(key)
            deleted_user_keys += 1

        logger.info(
            f"Deleted {deleted_deployment_keys} deployment keys "
            f"and {deleted_user_keys} user index keys from Redis"
        )
    else:
        logger.warning(f"Skipping Redis cleanup due to {errors} migration errors")

    await redis_client.close()

    logger.info(
        f"Migration complete: {migrated} migrated, {skipped} skipped, {errors} errors"
    )


if __name__ == "__main__":
    asyncio.run(migrate())
