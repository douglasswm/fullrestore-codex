"""
Authentication API router.
T054 [US1] - GitHub OAuth callback and token refresh endpoints.
"""

from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src.api.middleware.auth import AuthenticatedUser, get_current_user
from src.api.middleware.rate_limit import GeneralRateLimit
from src.config.database import get_db
from src.config.settings import get_settings
from src.services.auth_service import auth_service
from src.services.github_service import github_service
from src.services.user_service import user_service

router = APIRouter(prefix="/auth", tags=["authentication"])
security = HTTPBearer()


class TokenResponse(BaseModel):
    """Response containing access and refresh tokens."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserResponse(BaseModel):
    """User information response."""

    id: str
    github_username: str
    avatar_url: str | None = None
    email: str | None = None


class AuthCallbackResponse(BaseModel):
    """Response from OAuth callback."""

    tokens: TokenResponse
    user: UserResponse
    github_app_installed: bool = False
    github_app_installation_url: str | None = None
    requires_installation: bool = False  # True if user must install GitHub App
    onboarding_required: bool = False  # True if user hasn't completed onboarding


class RefreshTokenRequest(BaseModel):
    """Request to refresh access token."""

    refresh_token: str


@router.get("/github")
async def github_oauth_redirect(
    _rate_limit: GeneralRateLimit = None,
) -> dict[str, str]:
    """Get GitHub OAuth authorization URL with CSRF state.

    Generates a secure state parameter stored in Redis for CSRF protection.
    Returns redirect URL and state for the OAuth flow.
    """
    state = await auth_service.generate_oauth_state()
    redirect_url = auth_service.get_github_oauth_url(state=state)
    return {"redirect_url": redirect_url, "state": state}


@router.get("/github/callback", response_model=AuthCallbackResponse)
async def github_oauth_callback(
    request: Request,
    code: str = Query(..., description="OAuth authorization code"),
    state: str = Query(..., description="CSRF state parameter"),
    _rate_limit: GeneralRateLimit = None,
) -> AuthCallbackResponse:
    """Handle GitHub OAuth callback.

    Exchanges the authorization code for tokens and creates a user session.
    Validates the CSRF state parameter to prevent cross-site request forgery.

    Args:
        code: OAuth authorization code from GitHub
        state: CSRF state parameter for validation (required)

    Returns:
        Tokens and user information
    """
    # Validate CSRF state
    if not await auth_service.validate_oauth_state(state):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state",
        )

    try:
        # Extract client info for token fingerprinting
        client_ip = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")

        token_pair, user_data = await auth_service.authenticate_with_github(
            code=code,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        settings = get_settings()

        # Generate GitHub App installation URL
        # Users need to install the app to grant repository access
        github_app_installation_url = None
        if settings.github_app_slug:
            github_app_installation_url = f"https://github.com/apps/{settings.github_app_slug}/installations/new"

        # Check if user has GitHub App installed and save installation ID
        # This proactively saves the installation ID during OAuth, which works even
        # when webhooks can't reach the server (e.g., localhost development)
        github_app_installed = False
        installation = await github_service.get_installation_for_user_by_id(user_data["github_id"])
        if installation:
            github_app_installed = True
            installation_id = installation.get("id")
            if installation_id:
                # Save installation ID to database (redundant with webhook, but works offline)
                await user_service.update_github_app_installation_id(UUID(user_data["db_user_id"]), installation_id)

        # Check onboarding status from database
        db_user_id = UUID(user_data["db_user_id"])
        onboarding_required = False

        try:
            async with get_db() as conn:
                row = await conn.fetchrow(
                    "SELECT onboarding_completed_at FROM users WHERE id = $1",
                    db_user_id,
                )
                onboarding_required = row is None or row.get("onboarding_completed_at") is None
        except Exception:
            # If DB check fails, assume onboarding not required
            pass

        return AuthCallbackResponse(
            tokens=TokenResponse(
                access_token=token_pair.access_token,
                refresh_token=token_pair.refresh_token,
                token_type=token_pair.token_type,
                expires_in=token_pair.expires_in,
            ),
            user=UserResponse(
                id=f"user_{user_data['github_id']}",
                github_username=user_data["github_username"],
                avatar_url=user_data.get("avatar_url"),
                email=user_data.get("email"),
            ),
            github_app_installed=github_app_installed,
            github_app_installation_url=github_app_installation_url,
            requires_installation=not github_app_installed,
            onboarding_required=onboarding_required,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Authentication failed: {e}",
        ) from e


@router.post("/refresh", response_model=TokenResponse)
async def refresh_access_token(
    http_request: Request,
    request: RefreshTokenRequest,
    _rate_limit: GeneralRateLimit = None,
) -> TokenResponse:
    """Refresh access token using refresh token.

    Args:
        http_request: HTTP request for client info
        request: Request containing the refresh token

    Returns:
        New access and refresh tokens
    """
    try:
        # Extract client info for new token fingerprinting
        client_ip = http_request.client.host if http_request.client else None
        user_agent = http_request.headers.get("user-agent")

        token_pair = await auth_service.refresh_tokens(
            refresh_token=request.refresh_token,
            client_ip=client_ip,
            user_agent=user_agent,
        )

        return TokenResponse(
            access_token=token_pair.access_token,
            refresh_token=token_pair.refresh_token,
            token_type=token_pair.token_type,
            expires_in=token_pair.expires_in,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        ) from e


@router.post("/logout")
async def logout(
    current_user: AuthenticatedUser = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict[str, str]:
    """Logout user and invalidate token.

    Blacklists the current JWT token so it cannot be used again.
    The token is added to a Redis blacklist until its natural expiry.

    Args:
        current_user: Authenticated user (validates token)
        credentials: HTTP bearer credentials containing the token

    Returns:
        Confirmation message
    """
    settings = get_settings()
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )

        # Blacklist the token if it has a JTI
        if jti := payload.get("jti"):
            await auth_service.blacklist_token(jti, payload.get("exp", 0))

    except Exception:
        # Token decode failed - still return success as user wants to logout
        pass

    return {"message": "Logged out successfully"}
