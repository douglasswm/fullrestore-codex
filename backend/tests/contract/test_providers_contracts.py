"""
Contract tests for providers endpoints.
T096 [US2] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.models.provider import (
    ProviderCredential,
    ProviderCredentialCreate,
    ProviderCredentialList,
    ProviderCredentialUpdate,
    ProviderHealth,
    ProviderType,
    ProviderValidationResult,
)


class TestProviderCredentialSchemas:
    """Test ProviderCredential Pydantic schema contracts."""

    def test_provider_credential_create_valid(self) -> None:
        """Valid ProviderCredentialCreate should pass validation."""
        credential = ProviderCredentialCreate(
            provider=ProviderType.DIGITALOCEAN,
            token="dop_v1_test_token_12345",
        )

        assert credential.provider == ProviderType.DIGITALOCEAN
        assert credential.token == "dop_v1_test_token_12345"

    def test_provider_credential_create_cloudflare(self) -> None:
        """ProviderCredentialCreate should accept Cloudflare."""
        credential = ProviderCredentialCreate(
            provider=ProviderType.CLOUDFLARE,
            token="cloudflare_api_token_xyz",
        )

        assert credential.provider == ProviderType.CLOUDFLARE

    def test_provider_credential_create_empty_token_fails(self) -> None:
        """Empty token should fail validation."""
        with pytest.raises(ValidationError):
            ProviderCredentialCreate(
                provider=ProviderType.DIGITALOCEAN,
                token="",
            )

    def test_provider_credential_update_valid(self) -> None:
        """Valid ProviderCredentialUpdate should pass validation."""
        update = ProviderCredentialUpdate(
            token="new_token_value",
        )

        assert update.token == "new_token_value"

    def test_provider_type_enum_values(self) -> None:
        """All provider types should be defined."""
        expected_providers = ["digitalocean", "cloudflare"]

        for provider in expected_providers:
            assert hasattr(ProviderType, provider.upper())


class TestProviderCredentialResponse:
    """Test ProviderCredential response schema."""

    def test_provider_credential_structure(self) -> None:
        """ProviderCredential should have required fields."""
        fields = set(ProviderCredential.model_fields.keys())

        required_fields = {
            "id",
            "user_id",
            "provider",
            "token_hint",
            "is_valid",
            "validated_at",
            "created_at",
            "updated_at",
        }
        assert required_fields.issubset(fields)

    def test_provider_credential_excludes_token(self) -> None:
        """ProviderCredential response should NOT include the actual token."""
        fields = set(ProviderCredential.model_fields.keys())

        # Token should not be exposed in response
        assert "token" not in fields

    def test_provider_credential_from_attributes(self) -> None:
        """ProviderCredential should support from_attributes for ORM."""
        credential = ProviderCredential(
            id=uuid4(),
            user_id=uuid4(),
            provider=ProviderType.DIGITALOCEAN,
            token_hint="5678",
            is_valid=True,
            validated_at=datetime.utcnow(),
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )

        assert credential.token_hint == "5678"
        assert credential.is_valid is True


class TestProviderCredentialList:
    """Test ProviderCredentialList schema."""

    def test_provider_credential_list_structure(self) -> None:
        """ProviderCredentialList should contain list of credentials."""
        credential = ProviderCredential(
            id=uuid4(),
            user_id=uuid4(),
            provider=ProviderType.DIGITALOCEAN,
            token_hint="1234",
            is_valid=True,
            validated_at=datetime.utcnow(),
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )

        cred_list = ProviderCredentialList(credentials=[credential])

        assert len(cred_list.credentials) == 1
        assert cred_list.credentials[0].provider == ProviderType.DIGITALOCEAN


class TestProviderHealthSchema:
    """Test ProviderHealth schema contracts."""

    def test_provider_health_structure(self) -> None:
        """ProviderHealth should have required fields."""
        fields = set(ProviderHealth.model_fields.keys())

        required_fields = {"provider", "is_healthy", "status", "message", "last_checked"}
        assert required_fields.issubset(fields)

    def test_provider_health_valid(self) -> None:
        """Valid ProviderHealth should pass validation."""
        health = ProviderHealth(
            provider=ProviderType.DIGITALOCEAN,
            is_healthy=True,
            status="none",
            message="All Systems Operational",
            last_checked=datetime.utcnow(),
        )

        assert health.is_healthy is True
        assert health.status == "none"

    def test_provider_health_unhealthy(self) -> None:
        """Unhealthy ProviderHealth should pass validation."""
        health = ProviderHealth(
            provider=ProviderType.CLOUDFLARE,
            is_healthy=False,
            status="major",
            message="Major System Outage",
            last_checked=datetime.utcnow(),
        )

        assert health.is_healthy is False
        assert health.status == "major"


class TestProviderValidationSchema:
    """Test ProviderValidationResult schema contracts."""

    def test_validation_result_structure(self) -> None:
        """ProviderValidationResult should have required fields."""
        fields = set(ProviderValidationResult.model_fields.keys())

        required_fields = {"is_valid", "provider", "account_info", "error_message"}
        assert required_fields.issubset(fields)

    def test_validation_result_success(self) -> None:
        """Successful validation should include account info."""
        result = ProviderValidationResult(
            is_valid=True,
            provider=ProviderType.DIGITALOCEAN,
            account_info={"email": "user@example.com", "account_id": "123"},
            error_message=None,
        )

        assert result.is_valid is True
        assert result.account_info["email"] == "user@example.com"
        assert result.error_message is None

    def test_validation_result_failure(self) -> None:
        """Failed validation should include error message."""
        result = ProviderValidationResult(
            is_valid=False,
            provider=ProviderType.CLOUDFLARE,
            account_info=None,
            error_message="Invalid API token",
        )

        assert result.is_valid is False
        assert result.account_info is None
        assert "Invalid" in result.error_message


class TestProviderAPIContracts:
    """Test provider API endpoint contracts."""

    def test_list_credentials_response_structure(self) -> None:
        """GET /api/providers should return ProviderCredentialList."""
        # Contract for list endpoint
        cred_list = ProviderCredentialList(credentials=[])
        assert hasattr(cred_list, "credentials")
        assert isinstance(cred_list.credentials, list)

    def test_add_credential_request_structure(self) -> None:
        """POST /api/providers should accept ProviderCredentialCreate."""
        # Contract for create endpoint
        create_request = ProviderCredentialCreate(
            provider=ProviderType.DIGITALOCEAN,
            token="test_token",
        )
        assert hasattr(create_request, "provider")
        assert hasattr(create_request, "token")

    def test_update_credential_request_structure(self) -> None:
        """PATCH /api/providers/{id} should accept ProviderCredentialUpdate."""
        # Contract for update endpoint
        update_request = ProviderCredentialUpdate(token="new_token")
        assert hasattr(update_request, "token")

    def test_verify_credential_response_structure(self) -> None:
        """POST /api/providers/{provider}/verify should return ProviderValidationResult."""
        # Contract for verify endpoint
        result = ProviderValidationResult(
            is_valid=True,
            provider=ProviderType.DIGITALOCEAN,
        )
        assert hasattr(result, "is_valid")
        assert hasattr(result, "provider")

    def test_health_endpoint_response_structure(self) -> None:
        """GET /api/providers/health should return list of ProviderHealth."""
        # Contract for health endpoint
        health = ProviderHealth(
            provider=ProviderType.DIGITALOCEAN,
            is_healthy=True,
            status="none",
            message="Operational",
            last_checked=datetime.utcnow(),
        )
        assert hasattr(health, "is_healthy")
        assert hasattr(health, "last_checked")


class TestProviderTokenHint:
    """Test token hint generation contracts."""

    def test_token_hint_format(self) -> None:
        """Token hint should be last 4 characters."""
        credential = ProviderCredential(
            id=uuid4(),
            user_id=uuid4(),
            provider=ProviderType.DIGITALOCEAN,
            token_hint="5678",  # Last 4 chars of token
            is_valid=True,
            validated_at=datetime.utcnow(),
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )

        assert len(credential.token_hint) == 4

    def test_token_hint_can_be_none(self) -> None:
        """Token hint can be None for newly created credentials."""
        credential = ProviderCredential(
            id=uuid4(),
            user_id=uuid4(),
            provider=ProviderType.DIGITALOCEAN,
            token_hint=None,
            is_valid=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )

        assert credential.token_hint is None
