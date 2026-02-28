"""
Security headers middleware.
Adds critical security headers to all responses.
"""

import secrets
from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from src.config.settings import get_settings


def generate_nonce() -> str:
    """Generate a cryptographically secure nonce for CSP.

    Returns:
        Base64-encoded 16-byte random nonce
    """
    return secrets.token_urlsafe(16)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware to add security headers to all responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Response],
    ) -> Response:
        """Add security headers to the response.

        Headers added:
        - X-Content-Type-Options: Prevents MIME type sniffing
        - X-Frame-Options: Prevents clickjacking
        - X-XSS-Protection: Legacy XSS protection
        - Referrer-Policy: Controls referrer information
        - Permissions-Policy: Restricts browser features
        - Content-Security-Policy: Controls resource loading with nonces
        - Strict-Transport-Security: HTTPS enforcement (production only)
        """
        # Generate nonce for this request (for inline scripts/styles if needed)
        nonce = generate_nonce()
        request.state.csp_nonce = nonce

        response = await call_next(request)
        settings = get_settings()

        # Prevent MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"

        # Prevent clickjacking
        response.headers["X-Frame-Options"] = "DENY"

        # Legacy XSS protection (for older browsers)
        response.headers["X-XSS-Protection"] = "1; mode=block"

        # Control referrer information
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Restrict browser features
        response.headers["Permissions-Policy"] = (
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()"
        )

        # Content Security Policy - using nonces instead of unsafe-inline
        # In production, use strict CSP with nonces
        # In development, allow unsafe-inline for hot-reload compatibility
        if settings.is_production:
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                f"script-src 'self' 'nonce-{nonce}' 'strict-dynamic'; "
                f"style-src 'self' 'nonce-{nonce}'; "
                "img-src 'self' data: https://avatars.githubusercontent.com; "
                "connect-src 'self' ws: wss:; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self'; "
                "upgrade-insecure-requests"
            )
        else:
            # Development: Allow unsafe-inline for hot-reload
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: https://avatars.githubusercontent.com; "
                "connect-src 'self' ws: wss: http://localhost:* http://127.0.0.1:*; "
                "frame-ancestors 'none'"
            )

        # Include nonce in response header for frontend to use
        response.headers["X-CSP-Nonce"] = nonce

        # HSTS - only in production to avoid issues with local development
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"

        return response
