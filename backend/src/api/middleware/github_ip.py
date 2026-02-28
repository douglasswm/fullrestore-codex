"""
GitHub IP allowlist middleware.
T200 Phase 0.3 - Blocks webhook requests from non-GitHub IPs in production.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import ClassVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from src.config.settings import get_settings
from src.services.github_ip_service import github_ip_service

logger = logging.getLogger(__name__)


class GitHubIPAllowlistMiddleware(BaseHTTPMiddleware):
    """Middleware to verify webhook requests come from GitHub IPs.

    Only active in production. In development, all IPs are allowed.
    """

    # Paths that require GitHub IP verification
    PROTECTED_PATHS: ClassVar[set[str]] = {"/api/webhooks/github", "/api/webhooks/atlantis"}

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Check if request IP is in GitHub's allowlist for webhook endpoints.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response from handler or 403 if IP not allowed
        """
        settings = get_settings()

        # Only check webhook endpoints
        if request.url.path not in self.PROTECTED_PATHS:
            return await call_next(request)

        # Get client IP (handle proxies)
        client_ip = self._get_client_ip(request)

        if not client_ip:
            logger.warning("Could not determine client IP for webhook request")
            return JSONResponse(
                status_code=403,
                content={"detail": "Could not determine client IP"},
            )

        # Check if IP is in GitHub's webhook range
        is_github = await github_ip_service.is_github_webhook_ip(client_ip)

        if not is_github:
            if settings.is_production:
                # SECURITY: Block non-GitHub IPs in production
                logger.warning(
                    f"Blocked webhook request from non-GitHub IP: {client_ip}",
                    extra={"client_ip": client_ip, "path": request.url.path},
                )
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Request not from GitHub IP range"},
                )
            else:
                # SECURITY: Log warning in development but allow for testing
                logger.warning(
                    f"SECURITY WARNING: Webhook request from non-GitHub IP in dev mode: {client_ip}. "
                    "This would be blocked in production.",
                    extra={"client_ip": client_ip, "path": request.url.path},
                )

        return await call_next(request)

    def _get_client_ip(self, request: Request) -> str | None:
        """Extract client IP from request, handling proxies.

        Checks headers in order:
        1. X-Forwarded-For (first IP in chain)
        2. X-Real-IP
        3. Direct client host

        Args:
            request: Incoming request

        Returns:
            Client IP address or None
        """
        # Check X-Forwarded-For header (common for load balancers)
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            # Take the first IP in the chain (original client)
            return forwarded_for.split(",")[0].strip()

        # Check X-Real-IP header
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()

        # Fall back to direct client
        if request.client:
            return request.client.host

        return None
