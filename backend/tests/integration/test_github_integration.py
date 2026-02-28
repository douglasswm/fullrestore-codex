"""
Integration tests for GitHub OAuth flow.
T050 [US1] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestGitHubOAuthFlow:
    """Test GitHub OAuth integration."""

    @pytest.mark.asyncio
    async def test_oauth_redirect_url_generation(self) -> None:
        """Generate OAuth redirect URL with correct parameters."""
        from src.services.github_service import GitHubService

        service = GitHubService()

        redirect_url = service.get_oauth_redirect_url()

        assert "github.com/login/oauth/authorize" in redirect_url
        assert "client_id=" in redirect_url
        assert "scope=" in redirect_url

    @pytest.mark.asyncio
    async def test_exchange_code_for_tokens(self) -> None:
        """Exchange OAuth code for access tokens."""
        from src.services.github_service import GitHubService

        service = GitHubService()

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.post.return_value = MagicMock(
                status_code=200,
                json=lambda: {
                    "access_token": "gho_abc123",
                    "token_type": "bearer",
                    "scope": "repo,user",
                },
            )

            result = await service.exchange_code("test-code")

            assert result["access_token"] == "gho_abc123"

    @pytest.mark.asyncio
    async def test_get_user_info(self) -> None:
        """Get GitHub user info from access token."""
        from src.services.github_service import GitHubService

        service = GitHubService()

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.get.return_value = MagicMock(
                status_code=200,
                json=lambda: {
                    "id": 12345678,
                    "login": "testuser",
                    "email": "test@example.com",
                    "avatar_url": "https://avatars.githubusercontent.com/u/12345678",
                },
            )

            user_info = await service.get_user_info("gho_abc123")

            assert user_info["id"] == 12345678
            assert user_info["login"] == "testuser"


class TestGitHubAppIntegration:
    """Test GitHub App integration for repository access."""

    @pytest.mark.asyncio
    async def test_list_user_repositories(self) -> None:
        """List repositories accessible by the user."""
        from src.services.github_service import GitHubService

        service = GitHubService()

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.get.return_value = MagicMock(
                status_code=200,
                json=lambda: [
                    {
                        "id": 123456,
                        "full_name": "user/repo1",
                        "default_branch": "main",
                        "private": False,
                    },
                    {
                        "id": 789012,
                        "full_name": "user/repo2",
                        "default_branch": "master",
                        "private": True,
                    },
                ],
            )

            repos = await service.list_user_repos("gho_abc123")

            assert len(repos) == 2
            assert repos[0]["full_name"] == "user/repo1"

    @pytest.mark.asyncio
    async def test_list_repository_files(self) -> None:
        """List files in a repository for analysis."""
        from src.services.github_service import GitHubService

        service = GitHubService()

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.get.return_value = MagicMock(
                status_code=200,
                json=lambda: {
                    "tree": [
                        {"path": "package.json", "type": "blob"},
                        {"path": "next.config.js", "type": "blob"},
                        {"path": "src", "type": "tree"},
                        {"path": "src/pages/index.tsx", "type": "blob"},
                    ]
                },
            )

            files = await service.list_files("user/repo", "main", "gho_abc123")

            assert "package.json" in files
            assert "next.config.js" in files

    @pytest.mark.asyncio
    async def test_get_file_content(self) -> None:
        """Get content of a specific file."""
        from src.services.github_service import GitHubService

        service = GitHubService()

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.get.return_value = MagicMock(
                status_code=200,
                json=lambda: {
                    "content": "eyJuYW1lIjogInRlc3QtYXBwIn0=",  # Base64: {"name": "test-app"}
                    "encoding": "base64",
                },
            )

            content = await service.get_file_content("user/repo", "package.json", "main", "gho_abc123")

            assert "test-app" in content


class TestGitHubRateLimiting:
    """Test GitHub API rate limit handling."""

    @pytest.mark.asyncio
    async def test_handle_rate_limit_response(self) -> None:
        """Handle rate limit exceeded response."""
        from src.services.github_service import GitHubRateLimitError, GitHubService

        service = GitHubService()

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value.__aenter__.return_value = mock_client
            mock_client.get.return_value = MagicMock(
                status_code=403,
                headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1234567890"},
                json=lambda: {"message": "API rate limit exceeded"},
            )

            with pytest.raises(GitHubRateLimitError):
                await service.list_user_repos("gho_abc123")


class TestGitHubWebhooks:
    """Test GitHub webhook integration."""

    @pytest.mark.asyncio
    async def test_verify_webhook_signature(self) -> None:
        """Verify webhook signature from GitHub."""
        from src.services.github_service import GitHubService

        service = GitHubService()

        payload = b'{"action": "push"}'
        # Signature would be computed with HMAC-SHA256
        signature = "sha256=test-signature"

        with patch.object(service, "_compute_signature") as mock_compute:
            mock_compute.return_value = signature

            is_valid = service.verify_webhook_signature(payload, signature)

            assert is_valid is True

    @pytest.mark.asyncio
    async def test_reject_invalid_signature(self) -> None:
        """Reject webhooks with invalid signatures."""
        from src.services.github_service import GitHubService

        service = GitHubService()

        payload = b'{"action": "push"}'
        invalid_signature = "sha256=invalid"

        with patch.object(service, "_compute_signature") as mock_compute:
            mock_compute.return_value = "sha256=correct-signature"

            is_valid = service.verify_webhook_signature(payload, invalid_signature)

            assert is_valid is False
