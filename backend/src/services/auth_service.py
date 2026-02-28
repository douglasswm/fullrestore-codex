"""
Authentication service for GitHub OAuth.
T053 [US1] - Implements GitHub OAuth flow and JWT token management.
"""

import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import redis.asyncio as aioredis
from pydantic import BaseModel

from src.api.middleware.auth import create_access_token, create_refresh_token
from src.config.settings import get_settings

# Constants for OAuth state and token blacklist
STATE_TTL = timedelta(minutes=10)
BLACKLIST_PREFIX = "token_blacklist:"
OAUTH_STATE_PREFIX = "oauth_state:"


class TokenPair(BaseModel):
    """Access and refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class GitHubTokenResponse(BaseModel):
    """Response from GitHub OAuth token exchange."""

    access_token: str
    token_type: str
    scope: str


class GitHubUserInfo(BaseModel):
    """GitHub user information."""

    id: int
    login: str
    avatar_url: str | None = None
    email: str | None = None
    name: str | None = None


class AuthService:
    """Service for handling authentication."""

    def __init__(self) -> None:
        settings = get_settings()
        self.github_client_id = settings.github_client_id
        self.github_client_secret = settings.github_client_secret
        self.github_oauth_url = "https://github.com/login/oauth"
        self.github_api_url = "https://api.github.com"
        self._redis: aioredis.Redis | None = None  # type: ignore[type-arg]

    async def _get_redis(self) -> aioredis.Redis:  # type: ignore[type-arg]
        """Get or create Redis connection."""
        if self._redis is None:
            settings = get_settings()
            self._redis = await aioredis.from_url(
                str(settings.redis_url),
                encoding="utf-8",
                decode_responses=True,
            )
        return self._redis

    async def generate_oauth_state(self) -> str:
        """Generate and store OAuth state in Redis for CSRF protection.

        Returns:
            Secure random state string
        """
        state = secrets.token_urlsafe(32)
        redis = await self._get_redis()
        await redis.setex(
            f"{OAUTH_STATE_PREFIX}{state}",
            int(STATE_TTL.total_seconds()),
            "valid",
        )
        return state

    async def validate_oauth_state(self, state: str) -> bool:
        """Validate and consume OAuth state (one-time use).

        Args:
            state: State parameter from OAuth callback

        Returns:
            True if state is valid and was consumed
        """
        if not state:
            return False
        redis = await self._get_redis()
        # Delete returns 1 if key existed and was deleted
        result = await redis.delete(f"{OAUTH_STATE_PREFIX}{state}")
        return result == 1

    async def blacklist_token(self, jti: str, exp_timestamp: int) -> None:
        """Add token JTI to blacklist until expiry.

        Args:
            jti: JWT token ID
            exp_timestamp: Token expiration timestamp
        """
        redis = await self._get_redis()
        ttl = max(0, exp_timestamp - int(time.time()))
        if ttl > 0:
            await redis.setex(f"{BLACKLIST_PREFIX}{jti}", ttl, "1")

    async def is_token_blacklisted(self, jti: str) -> bool:
        """Check if token is blacklisted.

        Args:
            jti: JWT token ID

        Returns:
            True if token is blacklisted
        """
        redis = await self._get_redis()
        return await redis.exists(f"{BLACKLIST_PREFIX}{jti}") == 1

    def get_github_oauth_url(self, state: str | None = None) -> str:
        """Generate GitHub OAuth authorization URL.

        Args:
            state: Optional state parameter for CSRF protection

        Returns:
            GitHub OAuth authorization URL
        """
        params = {
            "client_id": self.github_client_id,
            "scope": "read:user user:email repo",
            "allow_signup": "true",
        }

        if state:
            params["state"] = state

        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{self.github_oauth_url}/authorize?{query_string}"

    async def exchange_code_for_token(self, code: str) -> GitHubTokenResponse:
        """Exchange OAuth code for GitHub access token.

        Args:
            code: OAuth authorization code from GitHub callback

        Returns:
            GitHub token response with access token

        Raises:
            httpx.HTTPStatusError: If GitHub API returns an error
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.github_oauth_url}/access_token",
                data={
                    "client_id": self.github_client_id,
                    "client_secret": self.github_client_secret,
                    "code": code,
                },
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()

            data = response.json()

            if "error" in data:
                # Security: Log the actual error for debugging but return sanitized message
                # to prevent information disclosure to clients
                import logging

                logger = logging.getLogger(__name__)
                error_code = data.get("error", "unknown")
                error_description = data.get("error_description", "")
                logger.warning(f"GitHub OAuth error: code={error_code}, description={error_description}")

                # Map known error codes to safe user-facing messages
                safe_messages = {
                    "bad_verification_code": "Authorization code is invalid or expired. Please try again.",
                    "incorrect_client_credentials": "Authentication configuration error. Please contact support.",
                    "redirect_uri_mismatch": "Authentication configuration error. Please contact support.",
                    "access_denied": "Access was denied. Please try again.",
                    "login_required": "Login is required. Please try again.",
                }
                safe_message = safe_messages.get(error_code, "Authentication failed. Please try again.")
                raise ValueError(safe_message)

            return GitHubTokenResponse(**data)

    async def get_github_user(self, access_token: str) -> GitHubUserInfo:
        """Get GitHub user information using access token.

        Args:
            access_token: GitHub OAuth access token

        Returns:
            GitHub user information
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.github_api_url}/user",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()

            return GitHubUserInfo(**response.json())

    async def get_github_user_email(self, access_token: str) -> str | None:
        """Get GitHub user's primary email.

        Args:
            access_token: GitHub OAuth access token

        Returns:
            Primary email address or None
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.github_api_url}/user/emails",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()

            emails = response.json()
            for email in emails:
                if email.get("primary") and email.get("verified"):
                    return email.get("email")

            # Return first verified email if no primary
            for email in emails:
                if email.get("verified"):
                    return email.get("email")

            return None

    async def authenticate_with_github(
        self,
        code: str,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[TokenPair, dict[str, Any]]:
        """Complete GitHub OAuth flow and create JWT tokens.

        Args:
            code: OAuth authorization code from GitHub callback
            client_ip: Client IP for token fingerprinting
            user_agent: User agent for token fingerprinting

        Returns:
            Tuple of (TokenPair, user_data dict)
        """
        # Import here to avoid circular imports
        from src.services.user_service import user_service

        # Exchange code for GitHub token
        github_token = await self.exchange_code_for_token(code)

        # Get user info from GitHub
        github_user = await self.get_github_user(github_token.access_token)

        # Get user email if not provided
        email = github_user.email
        if not email:
            email = await self.get_github_user_email(github_token.access_token)

        # Upsert user to database (creates on first login, updates on re-login)
        db_user = await user_service.upsert_user(
            github_id=github_user.id,
            github_username=github_user.login,
            email=email,
            avatar_url=str(github_user.avatar_url) if github_user.avatar_url else None,
        )

        # Create user data for response
        user_data = {
            "github_id": github_user.id,
            "github_username": github_user.login,
            "avatar_url": github_user.avatar_url,
            "email": email,
            "github_access_token": github_token.access_token,
            "db_user_id": str(db_user.id),  # Include database UUID for reference
        }

        # Keep external format for backward compatibility with frontend
        # Internal DB UUID is available via db_user.id
        user_id = f"user_{github_user.id}"

        # Create JWT tokens (still uses "user_{github_id}" format for compatibility)
        # Include client fingerprint for token binding security
        access_token = create_access_token(
            user_id=user_id,
            github_username=github_user.login,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        refresh_token = create_refresh_token(
            user_id=user_id,
            github_username=github_user.login,
            client_ip=client_ip,
            user_agent=user_agent,
        )

        token_pair = TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=get_settings().jwt_access_token_expire_minutes * 60,
        )

        return token_pair, user_data

    async def refresh_tokens(
        self,
        refresh_token: str,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPair:
        """Refresh access token using refresh token.

        Args:
            refresh_token: Valid refresh token
            client_ip: Client IP for new token fingerprinting
            user_agent: User agent for new token fingerprinting

        Returns:
            New token pair

        Raises:
            ValueError: If refresh token is invalid
        """
        import jwt
        from jwt import PyJWTError

        try:
            _settings = get_settings()
            payload = jwt.decode(
                refresh_token,
                _settings.jwt_secret_key,
                algorithms=[_settings.jwt_algorithm],
            )

            if payload.get("type") != "refresh":
                raise ValueError("Invalid token type")

            user_id = payload.get("sub")
            if not user_id:
                raise ValueError("Invalid token payload")

            # Check expiration
            exp = payload.get("exp")
            if exp and datetime.fromtimestamp(exp, tz=UTC) < datetime.now(UTC):
                raise ValueError("Refresh token expired")

            # Generate new tokens with client fingerprinting
            # In production, fetch user data from database
            access_token = create_access_token(
                user_id=user_id,
                github_username=payload.get("github_username", ""),
                client_ip=client_ip,
                user_agent=user_agent,
            )
            new_refresh_token = create_refresh_token(
                user_id=user_id,
                github_username=payload.get("github_username", ""),
                client_ip=client_ip,
                user_agent=user_agent,
            )

            return TokenPair(
                access_token=access_token,
                refresh_token=new_refresh_token,
                expires_in=get_settings().jwt_access_token_expire_minutes * 60,
            )

        except PyJWTError as e:
            raise ValueError(f"Invalid refresh token: {e}") from e


# Singleton instance
auth_service = AuthService()
