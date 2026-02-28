"""
Shared exceptions for the FullRestore application.
These exceptions are defined here to avoid circular imports.
"""

from typing import Any

from fastapi import status


class FullRestoreError(Exception):
    """Base exception for FullRestore application errors."""

    def __init__(
        self,
        message: str,
        error_code: str = "internal_error",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details
        super().__init__(message)


class NotFoundError(FullRestoreError):
    """Resource not found error."""

    def __init__(self, resource: str, resource_id: str | None = None) -> None:
        message = f"{resource} not found"
        if resource_id:
            message = f"{resource} with ID '{resource_id}' not found"
        super().__init__(
            message=message,
            error_code="not_found",
            status_code=status.HTTP_404_NOT_FOUND,
            details={"resource": resource, "resource_id": resource_id},
        )


class ValidationError(FullRestoreError):
    """Input validation error."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(
            message=message,
            error_code="validation_error",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details={"field": field} if field else None,
        )


class AuthorizationError(FullRestoreError):
    """Authorization/permission error."""

    def __init__(self, message: str = "Access denied") -> None:
        super().__init__(
            message=message,
            error_code="forbidden",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class ProviderError(FullRestoreError):
    """Cloud provider error."""

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(
            message=f"Provider error ({provider}): {message}",
            error_code="provider_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
            details={"provider": provider},
        )


class RateLimitError(FullRestoreError):
    """Rate limit exceeded error."""

    def __init__(self, retry_after: int = 60) -> None:
        super().__init__(
            message=f"Rate limit exceeded. Please retry after {retry_after} seconds.",
            error_code="rate_limit_exceeded",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after": retry_after},
        )


class QuotaExceededError(FullRestoreError):
    """Quota exceeded error."""

    def __init__(
        self,
        message: str = "Quota exceeded",
        quota_type: str = "unknown",
        current: int = 0,
        limit: int = 0,
    ) -> None:
        super().__init__(
            message=message,
            error_code="quota_exceeded",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"quota_type": quota_type, "current": current, "limit": limit},
        )
