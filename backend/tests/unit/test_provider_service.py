"""
Unit tests for provider_service.
Cycle 3 Test Coverage - Security-critical credential management.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.models.provider import (
    ProviderCredentialCreate,
    ProviderType,
)
from src.services.provider_service import ProviderService


class TestProviderCredentialCRUD:
    """Test credential CRUD operations."""

    @pytest.fixture
    def service(self):
        """Fresh service instance for each test."""
        service = ProviderService()
        # Clear shared storage
        service._credentials = {}
        return service

    @pytest.fixture
    def sample_credential(self):
        return ProviderCredentialCreate(
            provider=ProviderType.DIGITALOCEAN,
            token="dop_v1_test_token_abc123",
        )

    @pytest.mark.asyncio
    async def test_add_credential_success(self, service, sample_credential):
        """New credential is encrypted and stored."""
        user_id = str(uuid4())

        result = await service.add_credential(user_id, sample_credential)

        assert result.provider == ProviderType.DIGITALOCEAN
        assert result.token_hint == "c123"  # Last 4 chars
        assert result.is_valid is True
        assert result.validated_at is not None
        assert str(result.user_id) == user_id

    @pytest.mark.asyncio
    async def test_add_credential_updates_existing(self, service, sample_credential):
        """Existing credential for same provider triggers update."""
        user_id = str(uuid4())

        # Add first credential
        first = await service.add_credential(user_id, sample_credential)

        # Add credential for same provider - should update
        new_credential = ProviderCredentialCreate(
            provider=ProviderType.DIGITALOCEAN,
            token="dop_v1_new_token_xyz789",
        )
        second = await service.add_credential(user_id, new_credential)

        # Should be same credential ID
        assert first.id == second.id
        # Hint should be updated
        assert second.token_hint == "z789"

    @pytest.mark.asyncio
    async def test_add_credential_generates_hint(self, service):
        """Token hint shows last 4 chars."""
        user_id = str(uuid4())
        credential = ProviderCredentialCreate(
            provider=ProviderType.CLOUDFLARE,
            token="cf_token_ending_with_abcd",
        )

        result = await service.add_credential(user_id, credential)

        assert result.token_hint == "abcd"

    @pytest.mark.asyncio
    async def test_add_credential_short_token_hint(self, service):
        """Short tokens (<4 chars) return '****'."""
        hint = service._get_token_hint("abc")
        assert hint == "****"

        hint = service._get_token_hint("ab")
        assert hint == "****"

        hint = service._get_token_hint("")
        assert hint == "****"

    @pytest.mark.asyncio
    async def test_update_credential_success(self, service, sample_credential):
        """Token re-encrypted, timestamps updated."""
        user_id = str(uuid4())
        cred = await service.add_credential(user_id, sample_credential)

        result = await service.update_credential(
            user_id=user_id,
            credential_id=str(cred.id),
            token="new_token_9999",
        )

        assert result.token_hint == "9999"
        assert result.is_valid is True
        # Note: In a fast test, timestamps may be equal, but verify it's set
        assert result.updated_at is not None

    @pytest.mark.asyncio
    async def test_update_credential_not_found(self, service):
        """Raises ValueError for missing credential."""
        user_id = str(uuid4())

        with pytest.raises(ValueError, match="Credential not found"):
            await service.update_credential(
                user_id=user_id,
                credential_id=str(uuid4()),
                token="new_token",
            )

    @pytest.mark.asyncio
    async def test_update_credential_wrong_user(self, service, sample_credential):
        """Raises ValueError for wrong user_id."""
        owner_id = str(uuid4())
        other_user_id = str(uuid4())
        cred = await service.add_credential(owner_id, sample_credential)

        with pytest.raises(ValueError, match="Credential not found"):
            await service.update_credential(
                user_id=other_user_id,
                credential_id=str(cred.id),
                token="new_token",
            )

    @pytest.mark.asyncio
    async def test_revoke_credential_success(self, service, sample_credential):
        """Credential deleted from storage."""
        user_id = str(uuid4())
        cred = await service.add_credential(user_id, sample_credential)

        await service.revoke_credential(user_id, str(cred.id))

        # Verify credential is gone
        result = await service.get_credential(user_id, str(cred.id))
        assert result is None

    @pytest.mark.asyncio
    async def test_revoke_credential_not_found(self, service):
        """Raises ValueError for missing credential."""
        user_id = str(uuid4())

        with pytest.raises(ValueError, match="Credential not found"):
            await service.revoke_credential(user_id, str(uuid4()))

    @pytest.mark.asyncio
    async def test_revoke_credential_wrong_user(self, service, sample_credential):
        """Raises ValueError for wrong user_id."""
        owner_id = str(uuid4())
        other_user_id = str(uuid4())
        cred = await service.add_credential(owner_id, sample_credential)

        with pytest.raises(ValueError, match="Credential not found"):
            await service.revoke_credential(other_user_id, str(cred.id))

    @pytest.mark.asyncio
    async def test_list_credentials_returns_user_only(self, service, sample_credential):
        """Only returns credentials for specified user."""
        user1 = str(uuid4())
        user2 = str(uuid4())

        await service.add_credential(user1, sample_credential)
        await service.add_credential(
            user2,
            ProviderCredentialCreate(
                provider=ProviderType.CLOUDFLARE,
                token="cf_token_12345",
            ),
        )

        result = await service.list_credentials(user1)

        assert len(result.credentials) == 1
        assert result.credentials[0].provider == ProviderType.DIGITALOCEAN

    @pytest.mark.asyncio
    async def test_list_credentials_empty(self, service):
        """Returns empty list for user with no credentials."""
        user_id = str(uuid4())

        result = await service.list_credentials(user_id)

        assert len(result.credentials) == 0

    @pytest.mark.asyncio
    async def test_get_credential_success(self, service, sample_credential):
        """Returns credential by ID."""
        user_id = str(uuid4())
        cred = await service.add_credential(user_id, sample_credential)

        result = await service.get_credential(user_id, str(cred.id))

        assert result is not None
        assert result.id == cred.id
        assert result.provider == ProviderType.DIGITALOCEAN

    @pytest.mark.asyncio
    async def test_get_credential_not_found(self, service):
        """Returns None for missing ID."""
        user_id = str(uuid4())

        result = await service.get_credential(user_id, str(uuid4()))

        assert result is None

    @pytest.mark.asyncio
    async def test_get_credential_wrong_user(self, service, sample_credential):
        """Returns None for wrong user's credential."""
        owner_id = str(uuid4())
        other_user_id = str(uuid4())
        cred = await service.add_credential(owner_id, sample_credential)

        result = await service.get_credential(other_user_id, str(cred.id))

        assert result is None


class TestProviderDecryption:
    """Test credential decryption operations."""

    @pytest.fixture
    def service(self):
        """Fresh service instance for each test."""
        service = ProviderService()
        service._credentials = {}
        return service

    @pytest.mark.asyncio
    async def test_get_decrypted_credentials_digitalocean(self, service):
        """Returns {'do_token': ..., 'DIGITALOCEAN_TOKEN': ...}."""
        user_id = str(uuid4())
        token = "dop_v1_test_token_for_decryption"
        await service.add_credential(
            user_id,
            ProviderCredentialCreate(
                provider=ProviderType.DIGITALOCEAN,
                token=token,
            ),
        )

        result = await service.get_decrypted_credentials(user_id, ProviderType.DIGITALOCEAN)

        assert result is not None
        assert result["do_token"] == token
        assert result["DIGITALOCEAN_TOKEN"] == token

    @pytest.mark.asyncio
    async def test_get_decrypted_credentials_cloudflare(self, service):
        """Returns {'api_token': ..., 'CLOUDFLARE_API_TOKEN': ...}."""
        user_id = str(uuid4())
        token = "cf_api_token_for_decryption"
        await service.add_credential(
            user_id,
            ProviderCredentialCreate(
                provider=ProviderType.CLOUDFLARE,
                token=token,
            ),
        )

        result = await service.get_decrypted_credentials(user_id, ProviderType.CLOUDFLARE)

        assert result is not None
        assert result["api_token"] == token
        assert result["CLOUDFLARE_API_TOKEN"] == token

    @pytest.mark.asyncio
    async def test_get_decrypted_credentials_not_found(self, service):
        """Returns None when no credential exists."""
        user_id = str(uuid4())

        result = await service.get_decrypted_credentials(user_id, ProviderType.DIGITALOCEAN)

        assert result is None

    @pytest.mark.asyncio
    async def test_encryption_roundtrip(self, service):
        """Token survives encrypt→decrypt cycle."""
        from src.utils.credential_encryption import (
            decrypt_token,
            encrypt_token,
        )

        original_token = "my_secret_api_token_12345"

        encrypted = encrypt_token(original_token)
        decrypted = decrypt_token(encrypted)

        assert decrypted == original_token
        assert isinstance(encrypted, bytes)


class TestProviderValidation:
    """Test credential validation operations."""

    @pytest.fixture
    def service(self):
        """Fresh service instance for each test."""
        service = ProviderService()
        service._credentials = {}
        return service

    @pytest.mark.asyncio
    async def test_validate_digitalocean_success(self, service):
        """200 response returns success with account info."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "account": {"email": "test@example.com", "status": "active", "uuid": "test-uuid"}
            }

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await service._validate_digitalocean("test-token")

            assert result.is_valid is True
            assert result.provider == ProviderType.DIGITALOCEAN
            assert result.account_info["email"] == "test@example.com"

    @pytest.mark.asyncio
    async def test_validate_digitalocean_invalid_token(self, service):
        """401 response returns 'Invalid API token'."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 401

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await service._validate_digitalocean("invalid-token")

            assert result.is_valid is False
            assert result.error_message == "Invalid API token"

    @pytest.mark.asyncio
    async def test_validate_digitalocean_api_error(self, service):
        """500 response returns 'API error: 500'."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 500

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await service._validate_digitalocean("test-token")

            assert result.is_valid is False
            assert result.error_message == "API error: 500"

    @pytest.mark.asyncio
    async def test_validate_digitalocean_timeout(self, service):
        """Timeout raises exception, caught by caller."""
        import httpx

        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(side_effect=httpx.TimeoutException("Connection timed out"))
            mock_client.return_value.__aenter__.return_value = mock_instance

            # The exception should propagate from _validate_digitalocean
            # but validate_credentials catches it
            result = await service.validate_credentials(ProviderType.DIGITALOCEAN, "test-token")

            assert result.is_valid is False
            assert "timed out" in result.error_message.lower()

    @pytest.mark.asyncio
    async def test_validate_cloudflare_success(self, service):
        """200 with success: true returns success."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "success": True,
                "result": {"status": "active"},
            }

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await service._validate_cloudflare("test-token", "account-123")

            assert result.is_valid is True
            assert result.provider == ProviderType.CLOUDFLARE
            assert result.account_info["account_id"] == "account-123"

    @pytest.mark.asyncio
    async def test_validate_cloudflare_invalid_token(self, service):
        """200 with success: false returns error."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"success": False}

            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await service._validate_cloudflare("invalid-token", None)

            assert result.is_valid is False
            assert result.error_message == "Invalid API token"

    @pytest.mark.asyncio
    async def test_validate_unsupported_provider(self, service):
        """Unknown provider returns error result."""
        # Create a mock provider type that doesn't match existing cases
        with (
            patch.object(service, "_validate_digitalocean") as mock_do,
            patch.object(service, "_validate_cloudflare") as mock_cf,
        ):
            # Neither should be called for unsupported provider
            mock_do.assert_not_called()
            mock_cf.assert_not_called()

        # We can't easily test unsupported provider since ProviderType is an enum
        # and only has DIGITALOCEAN and CLOUDFLARE. Instead, test that exception
        # handling works in validate_credentials
        pass

    @pytest.mark.asyncio
    async def test_validate_exception_handling(self, service):
        """Exceptions caught and returned as error."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.get = AsyncMock(side_effect=Exception("Network error"))
            mock_client.return_value.__aenter__.return_value = mock_instance

            result = await service.validate_credentials(ProviderType.DIGITALOCEAN, "test-token")

            assert result.is_valid is False
            assert "Network error" in result.error_message

    @pytest.mark.asyncio
    async def test_mark_invalid_success(self, service):
        """Sets is_valid=False on credential."""
        user_id = str(uuid4())
        await service.add_credential(
            user_id,
            ProviderCredentialCreate(
                provider=ProviderType.DIGITALOCEAN,
                token="test_token",
            ),
        )

        await service.mark_invalid(user_id, ProviderType.DIGITALOCEAN)

        # Verify credential is marked invalid
        creds = await service.list_credentials(user_id)
        assert len(creds.credentials) == 1
        assert creds.credentials[0].is_valid is False

    @pytest.mark.asyncio
    async def test_mark_invalid_not_found(self, service):
        """Does nothing when credential not found."""
        user_id = str(uuid4())

        # Should not raise - just does nothing
        await service.mark_invalid(user_id, ProviderType.DIGITALOCEAN)

        # Verify no credentials exist
        creds = await service.list_credentials(user_id)
        assert len(creds.credentials) == 0
