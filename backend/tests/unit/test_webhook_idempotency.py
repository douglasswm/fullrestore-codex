"""
Unit tests for Redis-backed webhook idempotency.
T200 Phase 0 - Security hardening prerequisites.

Tests for:
- Redis SET with TTL for processed deliveries
- Cross-instance idempotency
- Survives server restarts
"""

from unittest.mock import AsyncMock, patch

import pytest


class TestRedisIdempotency:
    """Test Redis-backed webhook idempotency."""

    @pytest.mark.asyncio
    async def test_first_delivery_processed(self):
        """First delivery with unique ID is processed."""
        from src.api.webhooks import is_duplicate_delivery, mark_delivery_processed

        delivery_id = "test-delivery-001"

        with patch("src.api.webhooks.get_redis") as mock_get_redis:
            mock_redis = AsyncMock()
            mock_redis.sismember = AsyncMock(return_value=False)
            mock_redis.sadd = AsyncMock()
            mock_redis.expire = AsyncMock()
            mock_get_redis.return_value.__aenter__.return_value = mock_redis

            is_dup = await is_duplicate_delivery(delivery_id)
            await mark_delivery_processed(delivery_id)

        assert is_dup is False
        mock_redis.sadd.assert_called_once()

    @pytest.mark.asyncio
    async def test_duplicate_delivery_rejected(self):
        """Duplicate delivery with same ID is rejected."""
        from src.api.webhooks import is_duplicate_delivery

        delivery_id = "test-delivery-002"

        with patch("src.api.webhooks.get_redis") as mock_get_redis:
            mock_redis = AsyncMock()
            mock_redis.sismember = AsyncMock(return_value=True)
            mock_get_redis.return_value.__aenter__.return_value = mock_redis

            is_dup = await is_duplicate_delivery(delivery_id)

        assert is_dup is True

    @pytest.mark.asyncio
    async def test_ttl_set_on_delivery(self):
        """Delivery ID expires after 24 hours."""
        from src.api.webhooks import mark_delivery_processed

        delivery_id = "test-delivery-003"

        with patch("src.api.webhooks.get_redis") as mock_get_redis:
            mock_redis = AsyncMock()
            mock_redis.sadd = AsyncMock()
            mock_redis.expire = AsyncMock()
            mock_get_redis.return_value.__aenter__.return_value = mock_redis

            await mark_delivery_processed(delivery_id)

        # Verify TTL is set to 24 hours (86400 seconds)
        mock_redis.expire.assert_called()
        call_args = mock_redis.expire.call_args
        assert call_args[0][1] == 86400  # 24 hours


class TestCrossInstanceIdempotency:
    """Test that idempotency works across instances."""

    @pytest.mark.asyncio
    async def test_delivery_seen_by_all_instances(self):
        """Delivery marked by one instance is seen by another."""
        from src.api.webhooks import is_duplicate_delivery, mark_delivery_processed

        delivery_id = "cross-instance-test"

        # Simulate shared Redis state
        shared_set = set()

        async def mock_sismember(key, value):
            return value in shared_set

        async def mock_sadd(key, value):
            shared_set.add(value)
            return 1

        with patch("src.api.webhooks.get_redis") as mock_get_redis:
            mock_redis = AsyncMock()
            mock_redis.sismember = mock_sismember
            mock_redis.sadd = mock_sadd
            mock_redis.expire = AsyncMock()
            mock_get_redis.return_value.__aenter__.return_value = mock_redis

            # Instance 1 processes the delivery
            is_dup_1 = await is_duplicate_delivery(delivery_id)
            assert is_dup_1 is False
            await mark_delivery_processed(delivery_id)

            # Instance 2 checks the same delivery
            is_dup_2 = await is_duplicate_delivery(delivery_id)
            assert is_dup_2 is True


class TestFallbackBehavior:
    """Test fallback when Redis is unavailable."""

    @pytest.mark.asyncio
    async def test_redis_unavailable_allows_processing(self):
        """When Redis fails, process anyway (fail open for availability)."""
        from src.api.webhooks import is_duplicate_delivery

        delivery_id = "test-delivery-redis-down"

        with patch("src.api.webhooks.get_redis") as mock_get_redis:
            mock_get_redis.return_value.__aenter__.side_effect = Exception("Redis connection failed")

            # Should return False (not duplicate) on Redis failure
            # to avoid dropping legitimate webhooks
            is_dup = await is_duplicate_delivery(delivery_id)

        assert is_dup is False


class TestRedisKeyFormat:
    """Test Redis key structure."""

    @pytest.mark.asyncio
    async def test_uses_correct_set_key(self):
        """Uses prefixed Redis SET key for namespace isolation."""
        from src.api.webhooks import mark_delivery_processed

        delivery_id = "test-delivery-key"

        with patch("src.api.webhooks.get_redis") as mock_get_redis:
            mock_redis = AsyncMock()
            mock_redis.sadd = AsyncMock()
            mock_redis.expire = AsyncMock()
            mock_get_redis.return_value.__aenter__.return_value = mock_redis

            await mark_delivery_processed(delivery_id)

        # Verify correct key pattern used
        call_args = mock_redis.sadd.call_args[0]
        assert call_args[0] == "webhook:processed_deliveries"
        assert call_args[1] == delivery_id
