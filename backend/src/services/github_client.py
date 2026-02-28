"""
Resilient GitHub API client with rate limiting and retry logic.
T200 Phase 0 - Security hardening prerequisites.

Features:
- Pre-flight rate limit check before every request
- Retry with exponential backoff for network errors
- Specific error types for different failure modes
- Tracks rate limit headers from responses
"""

import asyncio
import contextlib
import logging
import time
from enum import Enum
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class GitHubErrorType(Enum):
    """Types of GitHub API errors."""

    RATE_LIMIT = "rate_limit"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    VALIDATION = "validation"
    AUTH = "auth"
    SERVER = "server"


class GitHubAPIError(Exception):
    """Error from GitHub API with specific error type."""

    def __init__(
        self,
        message: str,
        error_type: GitHubErrorType,
        status_code: int | None = None,
        reset_at: int | None = None,
    ):
        super().__init__(message)
        self.error_type = error_type
        self.status_code = status_code
        self.reset_at = reset_at


class ResilientGitHubClient:
    """GitHub API client with built-in resilience patterns."""

    API_URL = "https://api.github.com"

    def __init__(
        self,
        timeout: float = 30.0,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 10.0,
    ):
        """Initialize the resilient client.

        Args:
            timeout: Request timeout in seconds
            max_retries: Maximum retry attempts for network errors
            base_delay: Initial delay for exponential backoff
            max_delay: Maximum delay between retries
        """
        self.timeout = timeout
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay

        # Rate limit tracking
        self._rate_limit_remaining: int | None = None
        self._rate_limit_reset: float | None = None

    def _check_rate_limit(self) -> None:
        """Check if rate limit allows making a request.

        Raises:
            GitHubAPIError: If rate limit is exhausted
        """
        if self._rate_limit_remaining is None:
            # No rate limit info yet, allow request
            return

        if self._rate_limit_remaining <= 0:
            # Check if reset time has passed
            if self._rate_limit_reset and time.time() >= self._rate_limit_reset:
                # Reset time passed, allow request
                self._rate_limit_remaining = None
                return

            raise GitHubAPIError(
                message="GitHub API rate limit exhausted",
                error_type=GitHubErrorType.RATE_LIMIT,
                status_code=403,
                reset_at=int(self._rate_limit_reset) if self._rate_limit_reset else None,
            )

    def _update_rate_limit(self, headers: httpx.Headers) -> None:
        """Update rate limit tracking from response headers.

        Args:
            headers: Response headers
        """
        remaining = headers.get("X-RateLimit-Remaining")
        reset = headers.get("X-RateLimit-Reset")

        if remaining is not None:
            with contextlib.suppress(ValueError):
                self._rate_limit_remaining = int(remaining)

        if reset is not None:
            with contextlib.suppress(ValueError):
                self._rate_limit_reset = float(reset)

    def _handle_error_response(self, response: httpx.Response) -> None:
        """Handle error response and raise appropriate error type.

        Args:
            response: HTTP response

        Raises:
            GitHubAPIError: With appropriate error type
        """
        status = response.status_code
        message = ""

        try:
            data = response.json()
            message = data.get("message", "Unknown error")
        except Exception:
            message = f"HTTP {status}"

        # Check for rate limit first
        if status == 403:
            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining == "0":
                reset = response.headers.get("X-RateLimit-Reset")
                raise GitHubAPIError(
                    message="Rate limit exceeded",
                    error_type=GitHubErrorType.RATE_LIMIT,
                    status_code=403,
                    reset_at=int(reset) if reset else None,
                )
            else:
                raise GitHubAPIError(
                    message=message,
                    error_type=GitHubErrorType.AUTH,
                    status_code=403,
                )

        if status == 404:
            raise GitHubAPIError(
                message=message,
                error_type=GitHubErrorType.NOT_FOUND,
                status_code=404,
            )

        if status == 409:
            raise GitHubAPIError(
                message=message,
                error_type=GitHubErrorType.CONFLICT,
                status_code=409,
            )

        if status == 422:
            raise GitHubAPIError(
                message=message,
                error_type=GitHubErrorType.VALIDATION,
                status_code=422,
            )

        if status >= 500:
            raise GitHubAPIError(
                message=message,
                error_type=GitHubErrorType.SERVER,
                status_code=status,
            )

        # Default to auth error for other 4xx
        if status >= 400:
            raise GitHubAPIError(
                message=message,
                error_type=GitHubErrorType.AUTH,
                status_code=status,
            )

    async def _request(
        self,
        method: str,
        path: str,
        token: str,
        json_data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Make a request with retry logic.

        Args:
            method: HTTP method
            path: API path
            token: GitHub access token
            json_data: Optional JSON body

        Returns:
            Response JSON data

        Raises:
            GitHubAPIError: On API errors
        """
        # Pre-flight rate limit check
        self._check_rate_limit()

        url = f"{self.API_URL}{path}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        }

        last_exception: Exception | None = None

        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    if method == "GET":
                        response = await client.get(url, headers=headers)
                    elif method == "POST":
                        response = await client.post(url, headers=headers, json=json_data)
                    elif method == "PUT":
                        response = await client.put(url, headers=headers, json=json_data)
                    elif method == "PATCH":
                        response = await client.patch(url, headers=headers, json=json_data)
                    elif method == "DELETE":
                        response = await client.delete(url, headers=headers)
                    else:
                        raise ValueError(f"Unsupported method: {method}")

                    # Update rate limit tracking
                    self._update_rate_limit(response.headers)

                    # Handle errors
                    if response.status_code >= 400:
                        self._handle_error_response(response)

                    return response.json()

            except (httpx.ConnectError, httpx.TimeoutException) as e:
                last_exception = e
                logger.warning(f"GitHub API request failed (attempt {attempt + 1}/{self.max_retries}): {e}")

                if attempt < self.max_retries - 1:
                    delay = min(
                        self.base_delay * (2**attempt),
                        self.max_delay,
                    )
                    await asyncio.sleep(delay)
                continue

            except GitHubAPIError:
                # Don't retry API errors (rate limit, not found, etc.)
                raise

        # Max retries exhausted
        raise GitHubAPIError(
            message=f"Request failed after {self.max_retries} retries: {last_exception}",
            error_type=GitHubErrorType.SERVER,
        )

    async def get(self, path: str, token: str) -> dict[str, Any]:
        """Make a GET request.

        Args:
            path: API path
            token: GitHub access token

        Returns:
            Response JSON data
        """
        return await self._request("GET", path, token)

    async def post(
        self,
        path: str,
        token: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Make a POST request.

        Args:
            path: API path
            token: GitHub access token
            data: Request body

        Returns:
            Response JSON data
        """
        return await self._request("POST", path, token, data)

    async def put(
        self,
        path: str,
        token: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Make a PUT request.

        Args:
            path: API path
            token: GitHub access token
            data: Request body

        Returns:
            Response JSON data
        """
        return await self._request("PUT", path, token, data)

    async def patch(
        self,
        path: str,
        token: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Make a PATCH request.

        Args:
            path: API path
            token: GitHub access token
            data: Request body

        Returns:
            Response JSON data
        """
        return await self._request("PATCH", path, token, data)

    async def delete(self, path: str, token: str) -> dict[str, Any]:
        """Make a DELETE request.

        Args:
            path: API path
            token: GitHub access token

        Returns:
            Response JSON data
        """
        return await self._request("DELETE", path, token)


# Singleton instance
resilient_github_client = ResilientGitHubClient()
