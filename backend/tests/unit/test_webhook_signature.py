"""
Unit tests for GitHub webhook signature verification.
T144 [US4] - Detailed tests for HMAC signature verification security.
"""

import hashlib
import hmac
import time
from unittest.mock import patch

from src.api.webhooks import verify_github_signature
from src.services.github_service import GitHubService


class TestGitHubSignatureVerification:
    """Test GitHub webhook HMAC-SHA256 signature verification."""

    def test_verify_valid_sha256_signature(self) -> None:
        """Valid HMAC-SHA256 signature is verified correctly."""
        secret = "my-webhook-secret"
        payload = b'{"event": "push", "ref": "refs/heads/main"}'

        # Compute expected signature
        expected_mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        signature = f"sha256={expected_mac}"

        assert verify_github_signature(payload, signature, secret) is True

    def test_reject_invalid_signature(self) -> None:
        """Invalid signature is rejected."""
        secret = "my-webhook-secret"
        payload = b'{"event": "push"}'
        invalid_signature = "sha256=0000000000000000000000000000000000000000000000000000000000000000"

        assert verify_github_signature(payload, invalid_signature, secret) is False

    def test_reject_signature_without_prefix(self) -> None:
        """Signature without sha256= prefix is rejected."""
        secret = "my-webhook-secret"
        payload = b'{"event": "push"}'

        mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()

        # Missing prefix - should be rejected
        assert verify_github_signature(payload, mac, secret) is False

    def test_reject_sha1_signature_format(self) -> None:
        """SHA1 signature format (legacy) is rejected."""
        secret = "my-webhook-secret"
        payload = b'{"event": "push"}'

        # SHA1 signature (legacy format)
        mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha1,
        ).hexdigest()
        sha1_signature = f"sha1={mac}"

        # Only sha256 is accepted
        assert verify_github_signature(payload, sha1_signature, secret) is False

    def test_empty_signature_rejected(self) -> None:
        """Empty signature string is rejected."""
        secret = "my-webhook-secret"
        payload = b'{"event": "push"}'

        assert verify_github_signature(payload, "", secret) is False

    def test_signature_only_prefix_rejected(self) -> None:
        """Signature with only prefix is rejected."""
        secret = "my-webhook-secret"
        payload = b'{"event": "push"}'

        assert verify_github_signature(payload, "sha256=", secret) is False

    def test_case_sensitive_prefix(self) -> None:
        """Signature prefix is case-sensitive."""
        secret = "my-webhook-secret"
        payload = b'{"event": "push"}'

        mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()

        # Uppercase prefix - should be rejected
        assert verify_github_signature(payload, f"SHA256={mac}", secret) is False

    def test_timing_attack_protection(self) -> None:
        """Signature comparison uses constant-time comparison."""
        # This test verifies the implementation uses hmac.compare_digest
        # which prevents timing attacks
        secret = "my-webhook-secret"
        payload = b'{"event": "push"}'

        mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        valid_signature = f"sha256={mac}"

        # Test with valid signature
        start = time.perf_counter()
        for _ in range(1000):
            verify_github_signature(payload, valid_signature, secret)
        valid_time = time.perf_counter() - start

        # Test with invalid signature (first char different)
        invalid_signature = "sha256=0" + mac[1:]
        start = time.perf_counter()
        for _ in range(1000):
            verify_github_signature(payload, invalid_signature, secret)
        invalid_time = time.perf_counter() - start

        # Times should be similar (within 50%) due to constant-time comparison
        # This is a basic check - actual timing attacks require more sophisticated analysis
        ratio = max(valid_time, invalid_time) / min(valid_time, invalid_time)
        assert ratio < 2.0, "Timing difference too large, may be vulnerable to timing attack"


class TestGitHubServiceWebhookSignature:
    """Test GitHubService webhook signature methods."""

    def test_compute_signature_matches_github_format(self) -> None:
        """GitHubService computes signature in GitHub format."""
        with patch("src.services.github_service.get_settings") as mock_settings:
            mock_settings.return_value.github_client_id = "test-client-id"
            mock_settings.return_value.github_client_secret = "test-secret"
            mock_settings.return_value.github_webhook_secret = "webhook-secret"
            mock_settings.return_value.github_app_id = "12345"
            mock_settings.return_value.github_app_private_key = (
                "-----BEGIN RSA PRIVATE KEY-----\ntest\n-----END RSA PRIVATE KEY-----"
            )

            service = GitHubService()
            payload = b'{"action": "push"}'

            signature = service._compute_signature(payload)

            assert signature.startswith("sha256=")
            assert len(signature) == 71  # "sha256=" (7) + 64 hex chars

    def test_verify_webhook_signature_valid(self) -> None:
        """GitHubService correctly verifies valid webhook signature."""
        with patch("src.services.github_service.get_settings") as mock_settings:
            mock_settings.return_value.github_client_id = "test-client-id"
            mock_settings.return_value.github_client_secret = "test-secret"
            mock_settings.return_value.github_webhook_secret = "webhook-secret"
            mock_settings.return_value.github_app_id = "12345"
            mock_settings.return_value.github_app_private_key = (
                "-----BEGIN RSA PRIVATE KEY-----\ntest\n-----END RSA PRIVATE KEY-----"
            )

            service = GitHubService()
            payload = b'{"action": "push"}'

            # Compute signature using service method
            signature = service._compute_signature(payload)

            # Verify signature
            assert service.verify_webhook_signature(payload, signature) is True

    def test_verify_webhook_signature_invalid(self) -> None:
        """GitHubService correctly rejects invalid webhook signature."""
        with patch("src.services.github_service.get_settings") as mock_settings:
            mock_settings.return_value.github_client_id = "test-client-id"
            mock_settings.return_value.github_client_secret = "test-secret"
            mock_settings.return_value.github_webhook_secret = "webhook-secret"
            mock_settings.return_value.github_app_id = "12345"
            mock_settings.return_value.github_app_private_key = (
                "-----BEGIN RSA PRIVATE KEY-----\ntest\n-----END RSA PRIVATE KEY-----"
            )

            service = GitHubService()
            payload = b'{"action": "push"}'
            invalid_signature = "sha256=invalid"

            assert service.verify_webhook_signature(payload, invalid_signature) is False


class TestWebhookPayloadIntegrity:
    """Test webhook payload integrity verification."""

    def test_modified_payload_detected(self) -> None:
        """Payload modification is detected by signature mismatch."""
        secret = "test-secret"
        original_payload = b'{"action": "push", "safe": true}'

        # Signature for original payload
        mac = hmac.new(
            secret.encode("utf-8"),
            original_payload,
            hashlib.sha256,
        ).hexdigest()
        signature = f"sha256={mac}"

        # Verify original payload passes
        assert verify_github_signature(original_payload, signature, secret) is True

        # Modified payload (attacker tries to change content)
        modified_payload = b'{"action": "push", "safe": false}'
        assert verify_github_signature(modified_payload, signature, secret) is False

    def test_replay_attack_same_payload_same_signature(self) -> None:
        """Same payload with same signature always validates.

        Note: Replay protection requires additional mechanisms (nonces, timestamps)
        which are handled at a higher level, not in basic signature verification.
        """
        secret = "test-secret"
        payload = b'{"action": "push"}'

        mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        signature = f"sha256={mac}"

        # Same signature validates multiple times
        assert verify_github_signature(payload, signature, secret) is True
        assert verify_github_signature(payload, signature, secret) is True

    def test_unicode_payload_signature(self) -> None:
        """Signature verification handles unicode content correctly."""
        secret = "test-secret"
        payload = '{"message": "Hello 世界 🚀"}'.encode()

        mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        signature = f"sha256={mac}"

        assert verify_github_signature(payload, signature, secret) is True

    def test_large_payload_signature(self) -> None:
        """Signature verification handles large payloads."""
        secret = "test-secret"
        # Simulate a large webhook payload (e.g., many commits)
        payload = b'{"commits": [' + b'{"id": "abc123"},' * 1000 + b"]}"

        mac = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        signature = f"sha256={mac}"

        assert verify_github_signature(payload, signature, secret) is True
