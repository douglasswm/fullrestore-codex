"""
Rate limiting middleware using Redis sliding window.
T190 [FR-057] - API rate limiting implementation.
"""

import time
from collections.abc import Awaitable, Callable
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Depends, Request
from starlette.responses import Response

from src.config.settings import get_settings
from src.exceptions import RateLimitError


class RateLimiter:
    """Redis-based rate limiter using sliding window algorithm."""

    # Redis key prefix
    KEY_PREFIX = "rate_limit:"

    # Default window size in seconds
    DEFAULT_WINDOW = 60

    def __init__(self) -> None:
        self._redis: aioredis.Redis | None = None
        self._settings = get_settings()

    async def _get_redis(self) -> aioredis.Redis:
        """Get or create Redis connection."""
        if self._redis is None:
            self._redis = await aioredis.from_url(
                str(self._settings.redis_url),
                encoding="utf-8",
                decode_responses=True,
            )
        return self._redis

    async def check_rate_limit(
        self,
        key: str,
        limit: int,
        window: int = DEFAULT_WINDOW,
    ) -> tuple[bool, int, int]:
        """Check if request is within rate limit.

        Uses sliding window log algorithm for accurate rate limiting.

        Args:
            key: Unique identifier (e.g., user_id:endpoint)
            limit: Maximum requests allowed in window
            window: Time window in seconds

        Returns:
            Tuple of (allowed, remaining, reset_time)
        """
        redis = await self._get_redis()
        full_key = f"{self.KEY_PREFIX}{key}"
        now = time.time()
        window_start = now - window

        # Use pipeline for atomic operations
        async with redis.pipeline() as pipe:
            # Remove old entries outside the window
            await pipe.zremrangebyscore(full_key, 0, window_start)
            # Count current requests in window
            await pipe.zcard(full_key)
            # Add current request with score = timestamp
            await pipe.zadd(full_key, {str(now): now})
            # Set expiry on the key
            await pipe.expire(full_key, window)
            results = await pipe.execute()

        current_count = results[1]
        remaining = max(0, limit - current_count - 1)
        reset_time = int(now + window)

        # Allow if under limit
        if current_count < limit:
            return True, remaining, reset_time

        # Over limit - remove the request we just added
        await redis.zrem(full_key, str(now))
        return False, 0, reset_time

    async def get_remaining(self, key: str, limit: int, window: int = DEFAULT_WINDOW) -> int:
        """Get remaining requests in current window.

        Args:
            key: Unique identifier
            limit: Maximum requests allowed
            window: Time window in seconds

        Returns:
            Number of remaining requests
        """
        redis = await self._get_redis()
        full_key = f"{self.KEY_PREFIX}{key}"
        now = time.time()
        window_start = now - window

        # Clean old entries and count
        await redis.zremrangebyscore(full_key, 0, window_start)
        current_count = await redis.zcard(full_key)

        return max(0, limit - current_count)


# Singleton instance
rate_limiter = RateLimiter()


def rate_limit(
    limit: int | None = None,
    window: int = 60,
    key_func: str = "user",
) -> "RateLimitDependency":
    """Create a rate limit dependency.

    Args:
        limit: Max requests per window (uses settings default if None)
        window: Time window in seconds
        key_func: Key function type ("user", "ip", "endpoint")

    Returns:
        Rate limit dependency
    """
    return RateLimitDependency(limit=limit, window=window, key_func=key_func)


class RateLimitDependency:
    """FastAPI dependency for rate limiting."""

    def __init__(
        self,
        limit: int | None = None,
        window: int = 60,
        key_func: str = "user",
    ) -> None:
        self.limit = limit
        self.window = window
        self.key_func = key_func

    async def __call__(self, request: Request) -> None:
        """Check rate limit for the request."""
        settings = get_settings()

        # Determine limit from settings if not specified
        limit = self.limit
        if limit is None:
            # Use endpoint-specific limits based on path
            path = request.url.path
            if "/deployments" in path and request.method == "POST":
                limit = settings.rate_limit_deployments
            elif "/analyze" in path or "/scan" in path:
                limit = settings.rate_limit_analysis
            else:
                limit = settings.rate_limit_general

        # Build rate limit key
        key = self._build_key(request)

        # Check rate limit
        allowed, remaining, reset_time = await rate_limiter.check_rate_limit(
            key=key,
            limit=limit,
            window=self.window,
        )

        # Add rate limit headers to response
        request.state.rate_limit_remaining = remaining
        request.state.rate_limit_limit = limit
        request.state.rate_limit_reset = reset_time

        if not allowed:
            raise RateLimitError(retry_after=self.window)

    def _build_key(self, request: Request) -> str:
        """Build rate limit key based on key_func.

        Args:
            request: FastAPI request

        Returns:
            Rate limit key string
        """
        user_or_ip_key = self._get_user_or_ip_key(request)

        if self.key_func == "user":
            return user_or_ip_key
        if self.key_func == "ip":
            return f"ip:{self._get_client_ip(request)}"
        if self.key_func == "endpoint":
            return f"{user_or_ip_key}:{request.url.path}"
        return f"global:{self._get_client_ip(request)}"

    def _get_user_or_ip_key(self, request: Request) -> str:
        """Get user ID key or fall back to IP key."""
        user = getattr(request.state, "user", None)
        if user and hasattr(user, "user_id"):
            return f"user:{user.user_id}"
        return f"ip:{self._get_client_ip(request)}"

    def _get_client_ip(self, request: Request) -> str:
        """Get client IP from request, handling proxies securely.

        Security Note:
        - X-Forwarded-For can be spoofed by clients
        - Only trust this header when behind a properly configured reverse proxy
        - The proxy MUST strip/overwrite X-Forwarded-For from client requests
        - Configure your load balancer to set the real client IP

        For production deployments:
        - AWS ALB/ELB: Automatically sets correct X-Forwarded-For
        - Nginx: Use 'real_ip_header X-Forwarded-For' with 'set_real_ip_from'
        - Cloudflare: Use CF-Connecting-IP header
        """
        settings = get_settings()

        # In production, prefer Cloudflare's verified header if available
        if settings.is_production:
            cf_ip = request.headers.get("CF-Connecting-IP")
            if cf_ip:
                return self._validate_ip(cf_ip)

        # Check for forwarded headers (behind proxy)
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            # Take first IP (client IP as set by trusted proxy)
            # IMPORTANT: This assumes the reverse proxy overwrites X-Forwarded-For
            client_ip = forwarded.split(",")[0].strip()
            return self._validate_ip(client_ip)

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return self._validate_ip(real_ip)

        # Direct connection
        if request.client:
            return request.client.host

        return "unknown"

    def _validate_ip(self, ip: str) -> str:
        """Validate and sanitize IP address.

        Args:
            ip: IP address string

        Returns:
            Validated IP or 'invalid' if malformed
        """
        import ipaddress

        try:
            # Parse and normalize the IP address
            # This handles both IPv4 and IPv6
            parsed = ipaddress.ip_address(ip.strip())
            return str(parsed)
        except ValueError:
            # Invalid IP format - could be an attack attempt
            return "invalid"


# Commonly used rate limit dependencies
GeneralRateLimit = Annotated[None, Depends(rate_limit())]
DeploymentRateLimit = Annotated[None, Depends(rate_limit(key_func="endpoint"))]
AnalysisRateLimit = Annotated[None, Depends(rate_limit(key_func="endpoint"))]


async def add_rate_limit_headers(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Middleware to add rate limit headers to responses.

    Add this to app middleware to include rate limit headers in all responses.
    """
    response = await call_next(request)

    # Add rate limit headers if available
    if hasattr(request.state, "rate_limit_remaining"):
        response.headers["X-RateLimit-Remaining"] = str(request.state.rate_limit_remaining)
        response.headers["X-RateLimit-Limit"] = str(request.state.rate_limit_limit)
        response.headers["X-RateLimit-Reset"] = str(request.state.rate_limit_reset)

    return response
