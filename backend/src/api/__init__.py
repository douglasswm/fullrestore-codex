"""
FastAPI application initialization.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from src.api.audit import router as audit_router
from src.api.auth import router as auth_router
from src.api.chat import router as chat_router
from src.api.codex_appserver import router as codex_appserver_router
from src.api.deployments import router as deployments_router
from src.api.groups import router as groups_router
from src.api.infrastructure import router as infrastructure_router
from src.api.middleware.security_headers import SecurityHeadersMiddleware
from src.api.pricing import router as pricing_router
from src.api.providers import router as providers_router
from src.api.quotas import router as quotas_router
from src.api.repositories import router as repositories_router
from src.api.state_storage import router as state_storage_router
from src.api.users import router as users_router
from src.api.webhooks import router as webhooks_router
from src.config.s3 import get_s3_client
from src.config.settings import get_settings


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Middleware to enforce request body size limits."""

    async def dispatch(self, request: Request, call_next) -> Response:
        """Check request body size before processing.

        Returns 413 Payload Too Large if Content-Length exceeds limit.
        """
        settings = get_settings()
        content_length = request.headers.get("content-length")

        if content_length:
            try:
                if int(content_length) > settings.max_request_body_size:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request body too large"},
                    )
            except ValueError:
                # Invalid content-length header, let it through for now
                pass

        return await call_next(request)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager for startup/shutdown."""
    settings = get_settings()

    # Startup
    if settings.is_development:
        # Ensure S3 buckets exist in development
        s3_client = get_s3_client()
        await s3_client.ensure_buckets_exist()

    yield

    # Shutdown
    # Add cleanup logic here if needed


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="FullRestore API",
        description="Natural Language to Infrastructure - Deploy applications with zero DevOps knowledge",
        version="0.1.0",
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
        openapi_url="/openapi.json" if settings.is_development else None,
        lifespan=lifespan,
    )

    # Add security headers middleware FIRST (executes last in response chain)
    app.add_middleware(SecurityHeadersMiddleware)

    # Add request body size limit middleware
    app.add_middleware(RequestSizeLimitMiddleware)

    # Configure CORS
    # Security: Only allow explicit origins, never use "*" with credentials
    origins = (
        [settings.frontend_url]
        if settings.is_production
        else [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8000",
        ]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "X-RateLimit-Remaining", "X-RateLimit-Limit", "X-RateLimit-Reset"],
    )

    # Exception handlers with CORS headers
    # These ensure error responses include CORS headers for cross-origin requests
    def _get_cors_headers(request: Request) -> dict[str, str]:
        """Get CORS headers based on request origin."""
        origin = request.headers.get("origin", "")
        if origin in origins:
            return {
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Credentials": "true",
            }
        return {}

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Handle HTTP exceptions with CORS headers."""
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=_get_cors_headers(request),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Handle validation errors with CORS headers.

        In production, we sanitize validation errors to prevent information disclosure
        about internal schema structure. In development, full details are returned.
        """
        if settings.is_production:
            # Sanitize validation errors in production
            # Only include field location and type, not internal details
            sanitized_errors = []
            for error in exc.errors():
                sanitized_error = {
                    "loc": error.get("loc", []),
                    "msg": _sanitize_validation_message(error.get("msg", "Validation error")),
                    "type": error.get("type", "value_error"),
                }
                sanitized_errors.append(sanitized_error)
            return JSONResponse(
                status_code=422,
                content={"detail": sanitized_errors},
                headers=_get_cors_headers(request),
            )
        else:
            # Full details in development
            return JSONResponse(
                status_code=422,
                content={"detail": exc.errors()},
                headers=_get_cors_headers(request),
            )

    def _sanitize_validation_message(msg: str) -> str:
        """Sanitize validation error message for production.

        Removes internal implementation details while keeping useful info.
        """
        # Map common internal error messages to user-friendly versions
        sanitized_patterns = {
            "field required": "This field is required",
            "value is not a valid": "Invalid value provided",
            "ensure this value": "Value does not meet requirements",
            "string does not match regex": "Invalid format",
            "value is not a valid email": "Invalid email address",
            "value is not a valid url": "Invalid URL",
            "value is not a valid integer": "Must be a number",
            "value is not a valid uuid": "Invalid identifier format",
        }

        msg_lower = msg.lower()
        for pattern, replacement in sanitized_patterns.items():
            if pattern in msg_lower:
                return replacement

        # For unknown patterns, return generic message
        # This prevents leaking internal schema details
        if len(msg) > 100 or any(char in msg for char in ["'", '"', "(", ")"]):
            return "Invalid value"

        return msg

    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """Handle unexpected exceptions with CORS headers."""
        logging.getLogger(__name__).exception(f"Unhandled exception: {exc}")
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
            headers=_get_cors_headers(request),
        )

    # Health check endpoint
    @app.get("/health", tags=["Health"])
    async def health_check() -> dict:
        """Health check endpoint for load balancers and monitoring."""
        return {"status": "healthy", "environment": settings.environment}

    # Prometheus metrics endpoint
    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        """Prometheus metrics endpoint."""
        from src.metrics import get_metrics, get_metrics_content_type

        return Response(
            content=get_metrics(),
            media_type=get_metrics_content_type(),
        )

    # Include routers
    app.include_router(audit_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(chat_router, prefix="/api")
    app.include_router(pricing_router, prefix="/api")
    app.include_router(repositories_router, prefix="/api")
    app.include_router(deployments_router, prefix="/api")
    app.include_router(providers_router, prefix="/api")
    app.include_router(groups_router, prefix="/api")
    app.include_router(infrastructure_router, prefix="/api")
    app.include_router(quotas_router, prefix="/api")
    app.include_router(state_storage_router, prefix="/api")
    app.include_router(users_router, prefix="/api")
    app.include_router(webhooks_router, prefix="/api")
    # Backward-compatible alias for older webhook setup docs (/api/v1/webhooks/github).
    app.include_router(webhooks_router, prefix="/api/v1")
    if settings.codex_appserver_enabled:
        app.include_router(codex_appserver_router, prefix="/api")

    return app


# Create the application instance
app = create_app()
