"""
API middleware components.
"""

from src.api.middleware.auth import (
    AuthenticatedUser,
    CurrentUser,
    OptionalUser,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    get_current_user_optional,
)
from src.api.middleware.errors import (
    AuthorizationError,
    ErrorResponse,
    FullRestoreError,
    NotFoundError,
    ProviderError,
    QuotaExceededError,
    RateLimitError,
    ValidationError,
    setup_error_handlers,
)
from src.api.middleware.quota import (
    DeploymentQuotaCheck,
    QuotaLimits,
    QuotaStatus,
    QuotaUsage,
    RepositoryQuotaCheck,
    check_deployment_quota,
    check_repository_quota,
    get_quota_status,
)
from src.api.middleware.rate_limit import (
    AnalysisRateLimit,
    DeploymentRateLimit,
    GeneralRateLimit,
    RateLimitDependency,
    add_rate_limit_headers,
    rate_limit,
    rate_limiter,
)
from src.api.middleware.tracing import setup_tracing

__all__ = [
    "AnalysisRateLimit",
    "AuthenticatedUser",
    "AuthorizationError",
    "CurrentUser",
    "DeploymentQuotaCheck",
    "DeploymentRateLimit",
    "ErrorResponse",
    "FullRestoreError",
    "GeneralRateLimit",
    "NotFoundError",
    "OptionalUser",
    "ProviderError",
    "QuotaExceededError",
    "QuotaLimits",
    "QuotaStatus",
    "QuotaUsage",
    "RateLimitDependency",
    "RateLimitError",
    "RepositoryQuotaCheck",
    "ValidationError",
    "add_rate_limit_headers",
    "check_deployment_quota",
    "check_repository_quota",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "get_current_user",
    "get_current_user_optional",
    "get_quota_status",
    "rate_limit",
    "rate_limiter",
    "setup_error_handlers",
    "setup_tracing",
]
