"""
Error handling middleware for consistent error responses.
"""

import traceback
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.config.settings import get_settings
from src.exceptions import (
    AuthorizationError,
    FullRestoreError,
    NotFoundError,
    ProviderError,
    QuotaExceededError,
    RateLimitError,
    ValidationError,
)


class ErrorResponse(BaseModel):
    """Standardized error response format (NFR-009, NFR-010)."""

    error: str
    message: str
    code: str | None = None
    details: dict[str, Any] | None = None
    request_id: str | None = None


# Re-export exceptions for backward compatibility
__all__ = [
    "AuthorizationError",
    "ErrorResponse",
    "FullRestoreError",
    "NotFoundError",
    "ProviderError",
    "QuotaExceededError",
    "RateLimitError",
    "ValidationError",
    "setup_error_handlers",
]


def setup_error_handlers(app: FastAPI) -> None:
    """Configure global error handlers for the application."""
    settings = get_settings()

    @app.exception_handler(RateLimitError)
    async def rate_limit_error_handler(request: Request, exc: RateLimitError) -> JSONResponse:
        """Handle rate limit errors with Retry-After header (NFR-002)."""
        response = ErrorResponse(
            error=exc.error_code,
            message=exc.message,
            code=exc.error_code,
            details=exc.details,
            request_id=request.headers.get("X-Request-ID"),
        )

        headers: dict[str, str] = {}
        if exc.details and "retry_after" in exc.details:
            headers["Retry-After"] = str(exc.details["retry_after"])

        return JSONResponse(
            status_code=exc.status_code,
            content=response.model_dump(exclude_none=True),
            headers=headers,
        )

    @app.exception_handler(FullRestoreError)
    async def fullrestore_error_handler(request: Request, exc: FullRestoreError) -> JSONResponse:
        """Handle FullRestore application errors."""
        response = ErrorResponse(
            error=exc.error_code,
            message=exc.message,
            code=exc.error_code,
            details=exc.details,
            request_id=request.headers.get("X-Request-ID"),
        )

        return JSONResponse(
            status_code=exc.status_code,
            content=response.model_dump(exclude_none=True),
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
        """Handle unexpected errors."""
        # Log the full traceback in development
        if settings.is_development:
            traceback.print_exc()

        response = ErrorResponse(
            error="internal_error",
            message="An unexpected error occurred" if settings.is_production else str(exc),
            request_id=request.headers.get("X-Request-ID"),
        )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=response.model_dump(exclude_none=True),
        )
