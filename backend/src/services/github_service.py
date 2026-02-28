"""
GitHub service for repository access and operations.
T055 [US1] - GitHub App integration for repository operations.
"""

import base64
import hashlib
import hmac
import time
from pathlib import Path
from typing import Any

import httpx
import jwt
from pydantic import BaseModel

from src.config.settings import get_settings


class GitHubRateLimitError(Exception):
    """Raised when GitHub API rate limit is exceeded."""

    def __init__(self, message: str, reset_at: int | None = None):
        super().__init__(message)
        self.reset_at = reset_at


class GitHubRepository(BaseModel):
    """GitHub repository information."""

    id: int
    full_name: str
    name: str
    owner: str
    default_branch: str
    private: bool
    html_url: str
    description: str | None = None


class GitHubService:
    """Service for GitHub API operations."""

    def __init__(self) -> None:
        self.api_url = "https://api.github.com"
        settings = get_settings()
        self.client_id = settings.github_client_id
        self.client_secret = settings.github_client_secret
        self.webhook_secret = settings.github_webhook_secret
        self.app_id = settings.github_app_id
        self._raw_private_key = settings.github_app_private_key
        # Cache for installation tokens
        self._installation_tokens: dict[int, tuple[str, float]] = {}
        # Cache for parsed private key
        self._parsed_private_key: str | None = None

    @property
    def app_private_key(self) -> str:
        """Get the raw private key (for backward compatibility)."""
        return self._raw_private_key

    @app_private_key.setter
    def app_private_key(self, value: str) -> None:
        """Set the raw private key and clear cache (for backward compatibility/testing)."""
        self._raw_private_key = value
        self._parsed_private_key = None  # Clear cache when key changes

    def _get_private_key(self) -> str:
        """Get the GitHub App private key, handling multiple formats securely.

        Supports:
        1. PEM format with escaped newlines (GITHUB_APP_PRIVATE_KEY="-----BEGIN...\\n...")
        2. Base64-encoded PEM (GITHUB_APP_PRIVATE_KEY_BASE64="base64string")
        3. File path (GITHUB_APP_PRIVATE_KEY_FILE="/path/to/key.pem")

        Returns:
            Decoded private key in PEM format

        Raises:
            ValueError: If private key cannot be loaded
        """
        if self._parsed_private_key:
            return self._parsed_private_key

        import logging
        import os

        logger = logging.getLogger(__name__)

        # Option 1: Check for file path
        key_file = os.environ.get("GITHUB_APP_PRIVATE_KEY_FILE")
        if key_file:
            try:
                with Path(key_file).open() as f:
                    self._parsed_private_key = f.read()
                    logger.info("Loaded GitHub App private key from file")
                    return self._parsed_private_key
            except OSError as e:
                logger.error(f"Failed to read private key file: {e}")
                raise ValueError(f"Cannot read private key file: {key_file}") from e

        # Option 2: Check for base64-encoded key
        key_base64 = os.environ.get("GITHUB_APP_PRIVATE_KEY_BASE64")
        if key_base64:
            try:
                self._parsed_private_key = base64.b64decode(key_base64).decode("utf-8")
                logger.info("Loaded GitHub App private key from base64")
                return self._parsed_private_key
            except Exception as e:
                logger.error(f"Failed to decode base64 private key: {e}")
                raise ValueError("Invalid base64-encoded private key") from e

        # Option 3: Raw key with escaped newlines (legacy support)
        if self._raw_private_key:
            # Handle escaped newlines from environment variable
            self._parsed_private_key = self._raw_private_key.replace("\\n", "\n")

            # Validate it looks like a PEM key
            if not self._parsed_private_key.startswith("-----BEGIN"):
                logger.error("Private key does not appear to be in PEM format")
                raise ValueError("Invalid private key format. Expected PEM format starting with '-----BEGIN'")

            logger.info("Loaded GitHub App private key from environment")
            return self._parsed_private_key

        raise ValueError(
            "GitHub App private key not configured. Set one of: "
            "GITHUB_APP_PRIVATE_KEY, GITHUB_APP_PRIVATE_KEY_BASE64, or GITHUB_APP_PRIVATE_KEY_FILE"
        )

    def _generate_app_jwt(self) -> str:
        """Generate a JWT for GitHub App authentication.

        Returns:
            JWT token string

        Raises:
            ValueError: If private key is not configured or invalid
        """
        now = int(time.time())
        payload = {
            "iat": now - 60,  # Issued 60 seconds ago to account for clock drift
            "exp": now + 600,  # Expires in 10 minutes (max allowed)
            "iss": self.app_id,
        }
        private_key = self._get_private_key()
        return jwt.encode(payload, private_key, algorithm="RS256")

    async def get_app_installations(self) -> list[dict[str, Any]]:
        """Get all installations of the GitHub App.

        Returns:
            List of installation objects
        """
        app_jwt = self._generate_app_jwt()
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/app/installations",
                headers={
                    "Authorization": f"Bearer {app_jwt}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def get_installation_for_user(self, github_username: str) -> dict[str, Any] | None:
        """Get the installation for a specific GitHub user.

        Args:
            github_username: GitHub username

        Returns:
            Installation object or None if not found
        """
        installations = await self.get_app_installations()
        for installation in installations:
            account = installation.get("account", {})
            if account.get("login", "").lower() == github_username.lower():
                return installation
        return None

    async def check_user_has_installation(self, github_user_id: int) -> bool:
        """Check if a GitHub user has the app installed on any account they have access to.

        Args:
            github_user_id: GitHub user ID (numeric)

        Returns:
            True if user has the app installed, False otherwise
        """
        import logging

        logger = logging.getLogger(__name__)

        try:
            installations = await self.get_app_installations()

            # Check if any installation belongs to this user
            for installation in installations:
                account = installation.get("account", {})
                if account.get("id") == github_user_id:
                    return True

            return False
        except Exception as e:
            logger.warning(f"Error checking installation status for user {github_user_id}: {e}")
            return False

    async def get_installation_for_user_by_id(self, github_user_id: int) -> dict[str, Any] | None:
        """Get the installation for a specific GitHub user by their numeric ID.

        Args:
            github_user_id: GitHub user ID (numeric)

        Returns:
            Installation object or None if not found
        """
        installations = await self.get_app_installations()
        for installation in installations:
            account = installation.get("account", {})
            if account.get("id") == github_user_id:
                return installation
        return None

    async def get_installation_for_repo(self, repo_full_name: str) -> dict[str, Any] | None:
        """Get the GitHub App installation for a repository.

        Args:
            repo_full_name: Repository full name in owner/repo format

        Returns:
            Installation object or None if app is not installed for the repository
        """
        if "/" not in repo_full_name:
            raise ValueError("repo_full_name must be in 'owner/repo' format")

        app_jwt = self._generate_app_jwt()
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/installation",
                headers={
                    "Authorization": f"Bearer {app_jwt}",
                    "Accept": "application/vnd.github+json",
                },
            )
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response.json()

    async def get_installation_access_token(self, installation_id: int) -> str:
        """Get an access token for a GitHub App installation.

        Args:
            installation_id: Installation ID

        Returns:
            Installation access token
        """
        # Check cache with proper TTL validation
        if installation_id in self._installation_tokens:
            token, expires_at = self._installation_tokens[installation_id]
            # Refresh 5 minutes before expiry to ensure token is valid for any operation
            if time.time() < expires_at - 300:
                return token
            # Token is expiring soon, remove from cache and fetch new one
            del self._installation_tokens[installation_id]

        app_jwt = self._generate_app_jwt()
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.api_url}/app/installations/{installation_id}/access_tokens",
                headers={
                    "Authorization": f"Bearer {app_jwt}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            data = response.json()

            token = data["token"]

            # Parse actual expiration time from GitHub's response (ISO 8601 format)
            expires_at_str = data.get("expires_at")
            if expires_at_str:
                from datetime import datetime

                try:
                    # Parse ISO 8601 timestamp
                    expires_dt = datetime.fromisoformat(expires_at_str.replace("Z", "+00:00"))
                    expires_at = expires_dt.timestamp()
                except (ValueError, AttributeError):
                    # Fallback: tokens last 1 hour, cache for 55 minutes
                    expires_at = time.time() + 3300
            else:
                # Fallback if no expires_at in response
                expires_at = time.time() + 3300

            self._installation_tokens[installation_id] = (token, expires_at)
            return token

    def invalidate_installation_token(self, installation_id: int) -> None:
        """Invalidate cached installation token.

        Call this when you receive a 401 from GitHub to force token refresh.

        Args:
            installation_id: Installation ID to invalidate
        """
        if installation_id in self._installation_tokens:
            del self._installation_tokens[installation_id]

    async def list_installation_repos(
        self,
        installation_id: int,
        page: int = 1,
        per_page: int = 30,
    ) -> tuple[list[dict[str, Any]], int]:
        """List repositories accessible by a GitHub App installation.

        Args:
            installation_id: Installation ID
            page: Page number for pagination
            per_page: Number of repos per page

        Returns:
            Tuple of (list of repository dicts, total count)
        """
        access_token = await self.get_installation_access_token(installation_id)

        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/installation/repositories",
                params={
                    "page": page,
                    "per_page": per_page,
                },
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            data = response.json()

            return data.get("repositories", []), data.get("total_count", 0)

    def get_oauth_redirect_url(self, state: str | None = None) -> str:
        """Generate OAuth redirect URL.

        Args:
            state: Optional state parameter for CSRF protection

        Returns:
            OAuth authorization URL
        """
        params = {
            "client_id": self.client_id,
            "scope": "read:user user:email repo",
        }

        if state:
            params["state"] = state

        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        return f"https://github.com/login/oauth/authorize?{query_string}"

    async def exchange_code(self, code: str) -> dict[str, Any]:
        """Exchange OAuth code for access token.

        Args:
            code: OAuth authorization code

        Returns:
            Token response with access_token
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://github.com/login/oauth/access_token",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                },
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            return response.json()

    async def get_user_info(self, access_token: str) -> dict[str, Any]:
        """Get authenticated user information.

        Args:
            access_token: GitHub OAuth access token

        Returns:
            User information dict
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/user",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def list_user_repos(
        self,
        access_token: str,
        page: int = 1,
        per_page: int = 30,
    ) -> list[dict[str, Any]]:
        """List repositories accessible by the user.

        Args:
            access_token: GitHub OAuth access token
            page: Page number for pagination
            per_page: Number of repos per page

        Returns:
            List of repository dicts

        Raises:
            GitHubRateLimitError: If rate limit exceeded
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/user/repos",
                params={
                    "page": page,
                    "per_page": per_page,
                    "sort": "updated",
                    "direction": "desc",
                },
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )

            # Check for rate limiting
            if response.status_code == 403:
                remaining = response.headers.get("X-RateLimit-Remaining")
                if remaining == "0":
                    reset_at = int(response.headers.get("X-RateLimit-Reset", 0))
                    raise GitHubRateLimitError(
                        "GitHub API rate limit exceeded",
                        reset_at=reset_at,
                    )

            response.raise_for_status()
            return response.json()

    async def get_repository(
        self,
        owner: str,
        repo: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Get repository information.

        Args:
            owner: Repository owner
            repo: Repository name
            access_token: GitHub OAuth access token

        Returns:
            Repository information dict
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{owner}/{repo}",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def list_branches(
        self,
        repo_full_name: str,
        access_token: str,
        per_page: int = 100,
    ) -> list[dict[str, Any]]:
        """List branches in a repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            access_token: GitHub access token
            per_page: Number of branches per page (max 100)

        Returns:
            List of branch objects with name and commit info
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/branches",
                params={"per_page": per_page},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def list_files(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
    ) -> list[str]:
        """List files in a repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            branch: Branch name
            access_token: GitHub OAuth access token

        Returns:
            List of file paths
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/git/trees/{branch}",
                params={"recursive": "1"},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()

            data = response.json()
            files = []

            for item in data.get("tree", []):
                if item.get("type") == "blob":
                    files.append(item.get("path"))

            return files

    async def get_file_content(
        self,
        repo_full_name: str,
        file_path: str,
        branch: str,
        access_token: str,
    ) -> str:
        """Get content of a file from repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            file_path: Path to file in repository
            branch: Branch name
            access_token: GitHub OAuth access token

        Returns:
            File content as string
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/contents/{file_path}",
                params={"ref": branch},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()

            data = response.json()
            content = data.get("content", "")
            encoding = data.get("encoding", "")

            if encoding == "base64":
                return base64.b64decode(content).decode("utf-8")

            return content

    async def get_raw_file(
        self,
        repo_full_name: str,
        file_path: str,
        branch: str,
        access_token: str,
    ) -> bytes:
        """Get raw file content from repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            file_path: Path to file in repository
            branch: Branch name
            access_token: GitHub OAuth access token

        Returns:
            Raw file content as bytes
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/contents/{file_path}",
                params={"ref": branch},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github.raw+json",
                },
            )
            response.raise_for_status()
            return response.content

    def _compute_signature(self, payload: bytes) -> str:
        """Compute HMAC-SHA256 signature for webhook verification.

        Args:
            payload: Webhook payload bytes

        Returns:
            Signature string in sha256=xxx format
        """
        mac = hmac.new(
            self.webhook_secret.encode("utf-8"),
            msg=payload,
            digestmod=hashlib.sha256,
        )
        return f"sha256={mac.hexdigest()}"

    def verify_webhook_signature(
        self,
        payload: bytes,
        signature: str,
    ) -> bool:
        """Verify GitHub webhook signature.

        Args:
            payload: Raw webhook payload bytes
            signature: Signature from X-Hub-Signature-256 header

        Returns:
            True if signature is valid
        """
        expected_signature = self._compute_signature(payload)
        return hmac.compare_digest(expected_signature, signature)

    async def create_webhook(
        self,
        repo_full_name: str,
        webhook_url: str,
        access_token: str,
        events: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a webhook for a repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            webhook_url: URL to receive webhook events
            access_token: GitHub OAuth access token
            events: List of events to subscribe to (default: push)

        Returns:
            Created webhook information
        """
        if events is None:
            events = ["push"]

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.api_url}/repos/{repo_full_name}/hooks",
                json={
                    "name": "web",
                    "active": True,
                    "events": events,
                    "config": {
                        "url": webhook_url,
                        "content_type": "json",
                        "secret": self.webhook_secret,
                    },
                },
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def delete_webhook(
        self,
        repo_full_name: str,
        hook_id: int,
        access_token: str,
    ) -> None:
        """Delete a webhook from a repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            hook_id: Webhook ID to delete
            access_token: GitHub OAuth access token
        """
        async with httpx.AsyncClient() as client:
            response = await client.delete(
                f"{self.api_url}/repos/{repo_full_name}/hooks/{hook_id}",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()

    # =========================================================================
    # GitOps Write Operations (Phase 3)
    # =========================================================================

    async def branch_exists(
        self,
        repo_full_name: str,
        branch_name: str,
        access_token: str,
    ) -> bool:
        """Check if a branch exists in a repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            branch_name: Branch name to check
            access_token: GitHub access token

        Returns:
            True if branch exists, False otherwise
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/git/refs/heads/{branch_name}",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            return response.status_code == 200

    async def list_pull_requests(
        self,
        repo_full_name: str,
        access_token: str,
        head: str | None = None,
        base: str | None = None,
        state: str = "open",
    ) -> list[dict[str, Any]]:
        """List pull requests for a repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            access_token: GitHub access token
            head: Filter by head branch (format: "branch" or "user:branch")
            base: Filter by base branch
            state: Filter by state ("open", "closed", "all")

        Returns:
            List of pull request objects
        """
        params: dict[str, str] = {"state": state}
        if head:
            # GitHub API requires head in format "user:branch" for cross-repo PRs
            # or just "branch" for same-repo PRs
            if ":" not in head:
                # Get owner from repo_full_name for same-repo PRs
                owner = repo_full_name.split("/")[0]
                params["head"] = f"{owner}:{head}"
            else:
                params["head"] = head
        if base:
            params["base"] = base

        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/pulls",
                params=params,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def create_branch(
        self,
        repo_full_name: str,
        branch_name: str,
        from_branch: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Create a new branch from an existing branch.

        Args:
            repo_full_name: "owner/repo"
            branch_name: New branch name (e.g., "fullrestore/deploy-abc123")
            from_branch: Source branch (e.g., "main")
            access_token: GitHub OAuth token with repo scope

        Returns:
            Branch reference object
        """
        async with httpx.AsyncClient() as client:
            # Get the SHA of the source branch
            ref_response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/git/refs/heads/{from_branch}",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            ref_response.raise_for_status()
            source_sha = ref_response.json()["object"]["sha"]

            # Create the new branch
            create_response = await client.post(
                f"{self.api_url}/repos/{repo_full_name}/git/refs",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
                json={
                    "ref": f"refs/heads/{branch_name}",
                    "sha": source_sha,
                },
            )
            create_response.raise_for_status()
            return create_response.json()

    async def create_or_update_file(
        self,
        repo_full_name: str,
        file_path: str,
        content: str,
        message: str,
        branch: str,
        access_token: str,
        sha: str | None = None,
    ) -> dict[str, Any]:
        """Create or update a file in a repository.

        Args:
            repo_full_name: "owner/repo"
            file_path: Path to file (e.g., "terraform/main.tf")
            content: File content (will be base64 encoded)
            message: Commit message
            branch: Target branch
            access_token: GitHub OAuth token
            sha: Existing file SHA (required for updates)

        Returns:
            Commit object
        """
        encoded_content = base64.b64encode(content.encode()).decode()

        payload: dict[str, Any] = {
            "message": message,
            "content": encoded_content,
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha

        async with httpx.AsyncClient() as client:
            response = await client.put(
                f"{self.api_url}/repos/{repo_full_name}/contents/{file_path}",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
                json=payload,
            )
            response.raise_for_status()
            return response.json()

    async def create_pull_request(
        self,
        repo_full_name: str,
        title: str,
        body: str,
        head: str,
        base: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Create a pull request.

        Args:
            repo_full_name: "owner/repo"
            title: PR title
            body: PR description (markdown)
            head: Source branch (e.g., "fullrestore/deploy-abc123")
            base: Target branch (e.g., "main")
            access_token: GitHub OAuth token

        Returns:
            Pull request object
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.api_url}/repos/{repo_full_name}/pulls",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
                json={
                    "title": title,
                    "body": body,
                    "head": head,
                    "base": base,
                },
            )
            response.raise_for_status()
            return response.json()

    async def merge_pull_request(
        self,
        repo_full_name: str,
        pull_number: int,
        commit_title: str,
        merge_method: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Merge a pull request.

        Args:
            repo_full_name: "owner/repo"
            pull_number: PR number
            commit_title: Merge commit title
            merge_method: "merge", "squash", or "rebase"
            access_token: GitHub OAuth token

        Returns:
            Merge result object
        """
        async with httpx.AsyncClient() as client:
            response = await client.put(
                f"{self.api_url}/repos/{repo_full_name}/pulls/{pull_number}/merge",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
                json={
                    "commit_title": commit_title,
                    "merge_method": merge_method,
                },
            )
            response.raise_for_status()
            return response.json()

    async def get_pull_request(
        self,
        repo_full_name: str,
        pull_number: int,
        access_token: str,
    ) -> dict[str, Any]:
        """Get pull request details."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/pulls/{pull_number}",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def get_pull_request_files(
        self,
        repo_full_name: str,
        pull_number: int,
        access_token: str,
    ) -> list[dict[str, Any]]:
        """Get files changed in a pull request."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/pulls/{pull_number}/files",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def get_pull_request_comments(
        self,
        repo_full_name: str,
        pull_number: int,
        access_token: str,
    ) -> list[dict[str, Any]]:
        """Get comments on a pull request (issue comments)."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/issues/{pull_number}/comments",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def create_issue_comment(
        self,
        repo_full_name: str,
        issue_number: int,
        body: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Create a comment on a pull request or issue.

        Args:
            repo_full_name: Repository in format 'owner/repo'
            issue_number: PR or issue number (PRs are issues in GitHub API)
            body: Comment body (Markdown supported)
            access_token: GitHub access token

        Returns:
            Created comment data from GitHub API
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.api_url}/repos/{repo_full_name}/issues/{issue_number}/comments",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
                json={"body": body},
            )
            response.raise_for_status()
            return response.json()

    async def create_issue_comment_reaction(
        self,
        repo_full_name: str,
        comment_id: int,
        content: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Create a reaction on an issue/PR comment.

        Args:
            repo_full_name: Repository in format 'owner/repo'
            comment_id: GitHub issue comment ID
            content: Reaction content (+1, -1, laugh, confused, heart, hooray, rocket, eyes)
            access_token: GitHub access token

        Returns:
            Created reaction data from GitHub API
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.api_url}/repos/{repo_full_name}/issues/comments/{comment_id}/reactions",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
                json={"content": content},
            )
            response.raise_for_status()
            return response.json()

    async def get_file_content_with_sha(
        self,
        repo_full_name: str,
        file_path: str,
        branch: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Get file content with SHA for updates.

        Args:
            repo_full_name: Full repository name (owner/repo)
            file_path: Path to file in repository
            branch: Branch name
            access_token: GitHub OAuth access token

        Returns:
            File content object including sha, content, and encoding
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/contents/{file_path}",
                params={"ref": branch},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def get_commits_for_path(
        self,
        repo_full_name: str,
        path: str,
        access_token: str,
        since: str | None = None,
        until: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get commits for a specific path in the repository.

        Args:
            repo_full_name: Full repository name (owner/repo)
            path: Path to filter commits by
            access_token: GitHub OAuth access token
            since: ISO 8601 format date to start from
            until: ISO 8601 format date to end at

        Returns:
            List of commit objects
        """
        params: dict[str, Any] = {"path": path, "per_page": 100}
        if since:
            params["since"] = since
        if until:
            params["until"] = until

        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/repos/{repo_full_name}/commits",
                params=params,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            return response.json()


# Singleton instance
github_service = GitHubService()
