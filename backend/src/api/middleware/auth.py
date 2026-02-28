"""
Authentication middleware with JWT validation.

Security hardening:
- JTI required on all tokens for revocation support
- Reduced token TTL (1h dev, 15min prod recommended)
- Token fingerprinting (client IP + user agent hash)
- All validation failures are logged
"""

import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from pydantic import BaseModel

from src.config.settings import get_settings

logger = logging.getLogger(__name__)
security = HTTPBearer()


class TokenPayload(BaseModel):
    """JWT token payload."""

    sub: str  # User ID
    exp: datetime
    iat: datetime
    type: str  # "access" or "refresh"
    jti: str  # JWT Token ID for blacklisting (now required)
    fingerprint: str | None = None  # Client fingerprint for binding


class AuthenticatedUser(BaseModel):
    """Authenticated user context."""

    user_id: str  # External format: "user_{github_id}"
    token_type: str
    github_username: str | None = None

    async def get_db_user_id(self) -> UUID | None:
        """Resolve to database UUID for FK operations.

        Returns:
            Database UUID if user exists, None otherwise
        """
        return await resolve_user_uuid(self.user_id)


async def resolve_user_uuid(user_id_str: str) -> UUID | None:
    """Resolve external user ID string to database UUID.

    Handles both formats:
    - "user_12345" -> lookup by github_id 12345
    - "550e8400-e29b-..." -> use as-is (future format)

    Args:
        user_id_str: External user ID string

    Returns:
        Database UUID if resolved, None otherwise
    """
    # Import here to avoid circular imports
    from src.services.user_service import user_service

    # Handle "user_{github_id}" format (current OAuth tokens)
    if user_id_str.startswith("user_"):
        github_id_str = user_id_str.removeprefix("user_")
        if not github_id_str.isdigit():
            return None
        user = await user_service.get_by_github_id(int(github_id_str))
        return user.id if user else None

    # Handle direct UUID format (future compatibility)
    try:
        return UUID(user_id_str)
    except ValueError:
        return None


def compute_fingerprint(client_ip: str | None, user_agent: str | None) -> str:
    """Compute a fingerprint from client IP and user agent.

    This binds the token to the client to detect token theft.

    Args:
        client_ip: Client IP address
        user_agent: User agent string

    Returns:
        SHA-256 hash of the combined values (first 16 chars)
    """
    data = f"{client_ip or 'unknown'}|{user_agent or 'unknown'}"
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def create_access_token(
    user_id: str | UUID,
    github_username: str | None = None,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> str:
    """Create a new access token for a user.

    Args:
        user_id: User identifier
        github_username: Optional GitHub username to include
        client_ip: Client IP for fingerprinting
        user_agent: User agent for fingerprinting

    Returns:
        Encoded JWT token
    """
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)

    payload = {
        "sub": str(user_id),
        "exp": expire,
        "iat": now,
        "type": "access",
        "jti": str(uuid.uuid4()),  # Required unique token ID for blacklisting
        "fingerprint": compute_fingerprint(client_ip, user_agent),
    }

    if github_username:
        payload["github_username"] = github_username

    logger.debug(
        f"Created access token for user {str(user_id)[:8]}..., expires in {settings.jwt_access_token_expire_minutes}m"
    )

    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(
    user_id: str | UUID,
    github_username: str = "",
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> str:
    """Create a new refresh token for a user.

    Args:
        user_id: User identifier
        github_username: GitHub username (included for token refresh)
        client_ip: Client IP for fingerprinting
        user_agent: User agent for fingerprinting

    Returns:
        Encoded JWT token
    """
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + timedelta(days=settings.jwt_refresh_token_expire_days)

    payload = {
        "sub": str(user_id),
        "exp": expire,
        "iat": now,
        "type": "refresh",
        "jti": str(uuid.uuid4()),  # Required unique token ID for blacklisting
        "fingerprint": compute_fingerprint(client_ip, user_agent),
        "github_username": github_username,
    }

    logger.debug(
        f"Created refresh token for user {str(user_id)[:8]}..., expires in {settings.jwt_refresh_token_expire_days}d"
    )

    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> TokenPayload:
    """Decode and validate a JWT token.

    Args:
        token: JWT token string

    Returns:
        Decoded token payload

    Raises:
        HTTPException: If token is invalid
    """
    settings = get_settings()

    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])

        # JTI is now required - reject tokens without it
        jti = payload.get("jti")
        if not jti:
            logger.warning(f"Token validation failed: missing JTI, user={payload.get('sub', 'unknown')[:8]}...")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing token ID",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return TokenPayload(
            sub=payload["sub"],
            exp=payload["exp"],
            iat=payload["iat"],
            type=payload["type"],
            jti=jti,
            fingerprint=payload.get("fingerprint"),
        )
    except PyJWTError as e:
        logger.warning(f"Token validation failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {e!s}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
) -> AuthenticatedUser:
    """Extract and validate current user from JWT token.

    Security checks:
    - Token type must be "access"
    - Token must not be blacklisted
    - Token fingerprint must match current client (if present)
    """
    from src.services.auth_service import auth_service

    token = credentials.credentials
    payload = decode_token(token)

    if payload.type != "access":
        logger.warning(f"Token validation failed: wrong type '{payload.type}', user={payload.sub[:8]}...")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Check if token is blacklisted
    if await auth_service.is_token_blacklisted(payload.jti):
        logger.warning(f"Token validation failed: revoked token, jti={payload.jti[:8]}..., user={payload.sub[:8]}...")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Verify fingerprint if present (optional for backwards compatibility)
    if payload.fingerprint:
        client_ip = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        current_fingerprint = compute_fingerprint(client_ip, user_agent)

        if payload.fingerprint != current_fingerprint:
            # SECURITY: Always log and block fingerprint mismatch - potential token theft
            # In development, still log as warning to help catch issues early
            logger.warning(
                f"Token validation failed: fingerprint mismatch, user={payload.sub[:8]}..., "
                f"expected={payload.fingerprint}, got={current_fingerprint}"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token binding verification failed",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # Decode the full payload to get github_username
    settings = get_settings()
    full_payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])

    return AuthenticatedUser(
        user_id=payload.sub,
        token_type=payload.type,
        github_username=full_payload.get("github_username"),
    )


async def get_current_user_optional(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> AuthenticatedUser | None:
    """Get current user if authenticated, None otherwise."""
    if credentials is None:
        return None

    try:
        return await get_current_user(request, credentials)
    except HTTPException:
        return None


# Type alias for dependency injection
CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
OptionalUser = Annotated[AuthenticatedUser | None, Depends(get_current_user_optional)]
