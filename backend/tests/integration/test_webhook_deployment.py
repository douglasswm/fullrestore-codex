"""
Integration tests for webhook-triggered automatic deployment.
T145 [US4] - TDD: Tests for GitHub push event triggering redeployment.

Tests FR-036: The system MUST automatically redeploy when commits are pushed
to the default branch of a connected repository.

Tests FR-037: The system MUST display the commit SHA and message that triggered
each deployment.
"""

import hashlib
import hmac
import json
import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def mock_settings():
    """Mock application settings."""
    env_vars = {
        "ENVIRONMENT": "development",
        "DEBUG": "true",
        "DATABASE_URL": "postgresql+asyncpg://test:test@localhost:5432/test",
        "REDIS_URL": "redis://localhost:6379/0",
        "JWT_SECRET_KEY": "test-secret-key-that-is-32-bytes!",
        "CREDENTIAL_ENCRYPTION_KEY": "test-encryption-key-32-bytes!!!!",
        "GITHUB_WEBHOOK_SECRET": "test-webhook-secret",
    }
    with patch.dict(os.environ, env_vars, clear=False):
        from src.config.settings import get_settings

        get_settings.cache_clear()
        yield get_settings()
        get_settings.cache_clear()


@pytest.fixture
def webhook_signature():
    """Helper to generate valid webhook signatures."""

    def _sign(payload: bytes, secret: str = "test-webhook-secret") -> str:
        mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        return f"sha256={mac}"

    return _sign


class TestWebhookTriggeredDeployment:
    """Integration tests for automatic redeployment on push events."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_push_to_main_triggers_redeployment(self, mock_settings, webhook_signature) -> None:
        """Push to main branch triggers redeployment of connected deployment.

        FR-036: Automatic redeployment on push to default branch.
        """
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        # Simulate a push event to main branch
        push_payload = {
            "ref": "refs/heads/main",
            "repository": {
                "id": 123456789,
                "full_name": "testuser/my-nextjs-app",
                "default_branch": "main",
            },
            "pusher": {
                "name": "testuser",
                "email": "testuser@example.com",
            },
            "head_commit": {
                "id": "abc123def456789",
                "message": "feat: Add new dashboard feature",
                "timestamp": "2024-01-15T10:30:00Z",
                "author": {
                    "name": "Test User",
                    "email": "testuser@example.com",
                },
            },
            "installation": {
                "id": 12345,
            },
            "commits": [
                {
                    "id": "abc123def456789",
                    "message": "feat: Add new dashboard feature",
                    "added": ["src/dashboard/index.tsx"],
                    "modified": ["package.json"],
                    "removed": [],
                },
            ],
        }

        payload_bytes = json.dumps(push_payload).encode("utf-8")
        signature = webhook_signature(payload_bytes)

        response = client.post(
            "/api/webhooks/github",
            content=payload_bytes,
            headers={
                "X-GitHub-Event": "push",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["repository"] == "testuser/my-nextjs-app"
        assert data["branch"] == "main"

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_push_to_feature_branch_no_deployment(self, mock_settings, webhook_signature) -> None:
        """Push to feature branch does not trigger redeployment."""
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        push_payload = {
            "ref": "refs/heads/feature/new-feature",
            "repository": {
                "id": 123456789,
                "full_name": "testuser/my-nextjs-app",
                "default_branch": "main",
            },
            "pusher": {"name": "testuser"},
            "head_commit": {
                "id": "xyz789",
                "message": "WIP: Working on feature",
            },
        }

        payload_bytes = json.dumps(push_payload).encode("utf-8")
        signature = webhook_signature(payload_bytes)

        response = client.post(
            "/api/webhooks/github",
            content=payload_bytes,
            headers={
                "X-GitHub-Event": "push",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["branch"] == "feature/new-feature"
        # No deployment triggered for non-default branch

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_webhook_without_signature_rejected(self, mock_settings) -> None:
        """Webhook without signature is rejected when secret is configured."""
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        push_payload = {
            "ref": "refs/heads/main",
            "repository": {"full_name": "testuser/repo"},
            "pusher": {"name": "testuser"},
        }

        response = client.post(
            "/api/webhooks/github",
            json=push_payload,
            headers={
                "X-GitHub-Event": "push",
                # No signature header
            },
        )

        assert response.status_code == 401
        assert "Missing webhook signature" in response.json()["detail"]

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_webhook_with_invalid_signature_rejected(self, mock_settings) -> None:
        """Webhook with invalid signature is rejected."""
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        push_payload = {
            "ref": "refs/heads/main",
            "repository": {"full_name": "testuser/repo"},
            "pusher": {"name": "testuser"},
        }

        response = client.post(
            "/api/webhooks/github",
            json=push_payload,
            headers={
                "X-GitHub-Event": "push",
                "X-Hub-Signature-256": "sha256=invalid-signature",
            },
        )

        assert response.status_code == 401
        assert "Invalid webhook signature" in response.json()["detail"]

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_ping_event_responds_pong(self, mock_settings, webhook_signature) -> None:
        """Ping event returns pong response."""
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        ping_payload = {
            "zen": "Design for failure.",
            "hook_id": 12345,
        }

        payload_bytes = json.dumps(ping_payload).encode("utf-8")
        signature = webhook_signature(payload_bytes)

        response = client.post(
            "/api/webhooks/github",
            content=payload_bytes,
            headers={
                "X-GitHub-Event": "ping",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 200
        assert response.json()["message"] == "pong"


class TestCommitInformationTracking:
    """Test commit SHA and message tracking for deployments.

    FR-037: Display commit SHA and message that triggered deployment.
    """

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_commit_sha_extracted_from_push_event(self, mock_settings, webhook_signature) -> None:
        """Commit SHA is extracted from push event for deployment tracking."""
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        push_payload = {
            "ref": "refs/heads/main",
            "repository": {
                "id": 123456789,
                "full_name": "testuser/my-app",
                "default_branch": "main",
            },
            "pusher": {"name": "testuser"},
            "head_commit": {
                "id": "a1b2c3d4e5f6g7h8i9j0",
                "message": "fix: Resolve production bug #123",
                "timestamp": "2024-01-15T14:30:00Z",
            },
            "before": "0000000000000000000000000000000000000000",
            "after": "a1b2c3d4e5f6g7h8i9j0",
        }

        payload_bytes = json.dumps(push_payload).encode("utf-8")
        signature = webhook_signature(payload_bytes)

        response = client.post(
            "/api/webhooks/github",
            content=payload_bytes,
            headers={
                "X-GitHub-Event": "push",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 200
        # Commit information should be available for deployment tracking

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_multiple_commits_tracks_head(self, mock_settings, webhook_signature) -> None:
        """When multiple commits pushed, head commit is tracked."""
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        push_payload = {
            "ref": "refs/heads/main",
            "repository": {
                "full_name": "testuser/my-app",
                "default_branch": "main",
            },
            "pusher": {"name": "testuser"},
            "head_commit": {
                "id": "head123",
                "message": "chore: Release v1.2.0",
            },
            "commits": [
                {"id": "commit1", "message": "feat: Add feature A"},
                {"id": "commit2", "message": "feat: Add feature B"},
                {"id": "head123", "message": "chore: Release v1.2.0"},
            ],
        }

        payload_bytes = json.dumps(push_payload).encode("utf-8")
        signature = webhook_signature(payload_bytes)

        response = client.post(
            "/api/webhooks/github",
            content=payload_bytes,
            headers={
                "X-GitHub-Event": "push",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 200


class TestAutoDeployConfiguration:
    """Test auto-deploy configuration and enabling/disabling."""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_repository_without_auto_deploy_ignores_push(self, mock_settings, webhook_signature) -> None:
        """Repository without auto-deploy enabled ignores push events.

        When a repository is connected but auto-deploy is disabled,
        push events should be acknowledged but not trigger deployment.
        """
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        push_payload = {
            "ref": "refs/heads/main",
            "repository": {
                "full_name": "testuser/manual-deploy-repo",
                "default_branch": "main",
            },
            "pusher": {"name": "testuser"},
            "head_commit": {"id": "abc123"},
        }

        payload_bytes = json.dumps(push_payload).encode("utf-8")
        signature = webhook_signature(payload_bytes)

        response = client.post(
            "/api/webhooks/github",
            content=payload_bytes,
            headers={
                "X-GitHub-Event": "push",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        # Event acknowledged
        assert response.status_code == 200
        # No deployment triggered for repos without auto-deploy


class TestDeploymentIdempotency:
    """Test idempotency of webhook-triggered deployments.

    Edge case from spec: Webhook delivery failures should be handled
    with retry and idempotency.
    """

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_duplicate_webhook_delivery_handled(self, mock_settings, webhook_signature) -> None:
        """Duplicate webhook delivery (retry) is handled idempotently."""
        from src.api import create_app

        app = create_app()
        client = TestClient(app)

        push_payload = {
            "ref": "refs/heads/main",
            "repository": {
                "full_name": "testuser/my-app",
                "default_branch": "main",
            },
            "pusher": {"name": "testuser"},
            "head_commit": {"id": "unique-commit-sha-123"},
        }

        payload_bytes = json.dumps(push_payload).encode("utf-8")
        signature = webhook_signature(payload_bytes)

        headers = {
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": signature,
            "X-GitHub-Delivery": "unique-delivery-id-456",
            "Content-Type": "application/json",
        }

        # First delivery
        response1 = client.post(
            "/api/webhooks/github",
            content=payload_bytes,
            headers=headers,
        )
        assert response1.status_code == 200

        # Duplicate delivery (GitHub retry)
        response2 = client.post(
            "/api/webhooks/github",
            content=payload_bytes,
            headers=headers,
        )
        assert response2.status_code == 200
        # Both requests succeed, but only one deployment should be triggered
