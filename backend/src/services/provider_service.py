"""
Provider credential management service.
T102 [US2] - Token encryption, validation, and storage.

REFACTORED: Now uses PostgreSQL with RLS instead of in-memory storage.
Credentials persist across restarts and are isolated per-tenant.
"""

import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel

from src.config.database import get_db_for_user
from src.models.provider import (
    ProviderCredential,
    ProviderCredentialCreate,
    ProviderCredentialList,
    ProviderType,
    ProviderValidationResult,
)
from src.utils.credential_encryption import decrypt_token, encrypt_token

logger = logging.getLogger(__name__)


class ProviderCredentialRecord(BaseModel):
    """Internal record for provider credentials."""

    id: UUID
    user_id: UUID
    provider: ProviderType
    encrypted_token: bytes
    token_hint: str
    is_valid: bool = True
    validated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ProviderService:
    """Service for managing provider credentials using PostgreSQL with RLS."""

    def _get_token_hint(self, token: str) -> str:
        """Get last 4 characters of token for display.

        Args:
            token: Full token

        Returns:
            Last 4 characters
        """
        return token[-4:] if len(token) >= 4 else "****"

    async def add_credential(
        self,
        user_id: str | UUID,
        credential: ProviderCredentialCreate,
    ) -> ProviderCredential:
        """Add a new provider credential.

        Args:
            user_id: User ID (UUID or string format)
            credential: Credential to add

        Returns:
            Created credential (without token)
        """
        # Resolve to UUID if string
        user_uuid = UUID(user_id) if isinstance(user_id, str) else user_id

        # Check for existing credential for this provider
        existing = await self._get_credential_by_provider(user_uuid, credential.provider)
        if existing:
            # Update existing instead
            return await self.update_credential(
                user_id=str(user_uuid),
                credential_id=str(existing.id),
                token=credential.token,
            )

        now = datetime.now(UTC)
        credential_id = uuid4()
        encrypted = encrypt_token(credential.token)
        token_hint = self._get_token_hint(credential.token)

        async with get_db_for_user(user_uuid) as conn:
            await conn.execute(
                """
                INSERT INTO provider_credentials
                (id, user_id, provider, encrypted_token, token_hint, is_valid, validated_at, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                """,
                credential_id,
                user_uuid,
                credential.provider.value,
                encrypted,
                token_hint,
                True,
                now,
                now,
                now,
            )

        logger.info(
            f"Created provider credential for user {str(user_uuid)[:8]}..., provider={credential.provider.value}"
        )

        return ProviderCredential(
            id=credential_id,
            user_id=user_uuid,
            provider=credential.provider,
            token_hint=token_hint,
            is_valid=True,
            validated_at=now,
            created_at=now,
            updated_at=now,
        )

    async def update_credential(
        self,
        user_id: str,
        credential_id: str,
        token: str,
    ) -> ProviderCredential:
        """Update an existing credential's token.

        Args:
            user_id: User ID
            credential_id: Credential ID
            token: New token

        Returns:
            Updated credential

        Raises:
            ValueError: If credential not found or doesn't belong to user
        """
        user_uuid = UUID(user_id)
        cred_uuid = UUID(credential_id)
        now = datetime.now(UTC)
        encrypted = encrypt_token(token)
        token_hint = self._get_token_hint(token)

        async with get_db_for_user(user_uuid) as conn:
            result = await conn.fetchrow(
                """
                UPDATE provider_credentials
                SET encrypted_token = $1, token_hint = $2, is_valid = $3,
                    validated_at = $4, updated_at = $5
                WHERE id = $6 AND user_id = $7
                RETURNING id, user_id, provider, token_hint, is_valid, validated_at, created_at, updated_at
                """,
                encrypted,
                token_hint,
                True,
                now,
                now,
                cred_uuid,
                user_uuid,
            )

            if not result:
                raise ValueError("Credential not found")

        logger.info(f"Updated provider credential {credential_id[:8]}... for user {user_id[:8]}...")

        return ProviderCredential(
            id=result["id"],
            user_id=result["user_id"],
            provider=ProviderType(result["provider"]),
            token_hint=result["token_hint"],
            is_valid=result["is_valid"],
            validated_at=result["validated_at"],
            created_at=result["created_at"],
            updated_at=result["updated_at"],
        )

    async def revoke_credential(
        self,
        user_id: str,
        credential_id: str,
    ) -> None:
        """Revoke/delete a credential.

        Args:
            user_id: User ID
            credential_id: Credential ID

        Raises:
            ValueError: If credential not found or doesn't belong to user
        """
        user_uuid = UUID(user_id)
        cred_uuid = UUID(credential_id)

        async with get_db_for_user(user_uuid) as conn:
            result = await conn.execute(
                """
                DELETE FROM provider_credentials
                WHERE id = $1 AND user_id = $2
                """,
                cred_uuid,
                user_uuid,
            )

            if result == "DELETE 0":
                raise ValueError("Credential not found")

        logger.info(f"Revoked provider credential {credential_id[:8]}... for user {user_id[:8]}...")

    async def list_credentials(
        self,
        user_id: str | UUID,
    ) -> ProviderCredentialList:
        """List all credentials for a user.

        Args:
            user_id: User ID

        Returns:
            List of credentials (without tokens)
        """
        user_uuid = UUID(user_id) if isinstance(user_id, str) else user_id

        async with get_db_for_user(user_uuid) as conn:
            rows = await conn.fetch(
                """
                SELECT id, user_id, provider, token_hint, is_valid, validated_at, created_at, updated_at
                FROM provider_credentials
                WHERE user_id = $1
                ORDER BY created_at DESC
                """,
                user_uuid,
            )

        credentials = [
            ProviderCredential(
                id=row["id"],
                user_id=row["user_id"],
                provider=ProviderType(row["provider"]),
                token_hint=row["token_hint"],
                is_valid=row["is_valid"],
                validated_at=row["validated_at"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

        return ProviderCredentialList(credentials=credentials)

    async def get_credential(
        self,
        user_id: str,
        credential_id: str,
    ) -> ProviderCredential | None:
        """Get a specific credential.

        Args:
            user_id: User ID
            credential_id: Credential ID

        Returns:
            Credential if found, None otherwise
        """
        user_uuid = UUID(user_id)
        cred_uuid = UUID(credential_id)

        async with get_db_for_user(user_uuid) as conn:
            row = await conn.fetchrow(
                """
                SELECT id, user_id, provider, token_hint, is_valid, validated_at, created_at, updated_at
                FROM provider_credentials
                WHERE id = $1 AND user_id = $2
                """,
                cred_uuid,
                user_uuid,
            )

        if not row:
            return None

        return ProviderCredential(
            id=row["id"],
            user_id=row["user_id"],
            provider=ProviderType(row["provider"]),
            token_hint=row["token_hint"],
            is_valid=row["is_valid"],
            validated_at=row["validated_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def get_credential_by_provider(
        self,
        user_id: UUID,
        provider: ProviderType,
    ) -> ProviderCredential | None:
        """Get credential for a specific provider (public API)."""
        return await self._get_credential_by_provider(user_id, provider)

    async def _get_credential_by_provider(
        self,
        user_id: UUID,
        provider: ProviderType,
    ) -> ProviderCredential | None:
        """Get credential for a specific provider.

        Args:
            user_id: User ID (UUID)
            provider: Provider type

        Returns:
            Credential if found
        """
        async with get_db_for_user(user_id) as conn:
            row = await conn.fetchrow(
                """
                SELECT id, user_id, provider, token_hint, is_valid, validated_at, created_at, updated_at
                FROM provider_credentials
                WHERE user_id = $1 AND provider = $2
                """,
                user_id,
                provider.value,
            )

        if not row:
            return None

        return ProviderCredential(
            id=row["id"],
            user_id=row["user_id"],
            provider=ProviderType(row["provider"]),
            token_hint=row["token_hint"],
            is_valid=row["is_valid"],
            validated_at=row["validated_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def get_decrypted_credentials(
        self,
        user_id: str | UUID,
        provider: ProviderType,
    ) -> dict[str, str] | None:
        """Get decrypted credentials for a provider.

        Args:
            user_id: User ID
            provider: Provider type

        Returns:
            Decrypted credentials dict or None
        """
        user_uuid = UUID(user_id) if isinstance(user_id, str) else user_id

        async with get_db_for_user(user_uuid) as conn:
            row = await conn.fetchrow(
                """
                SELECT encrypted_token
                FROM provider_credentials
                WHERE user_id = $1 AND provider = $2 AND is_valid = true
                """,
                user_uuid,
                provider.value,
            )

        if not row:
            return None

        token = decrypt_token(row["encrypted_token"])

        # Return provider-specific credential dict
        if provider == ProviderType.DIGITALOCEAN:
            return {"do_token": token, "DIGITALOCEAN_TOKEN": token}
        elif provider == ProviderType.CLOUDFLARE:
            return {"api_token": token, "CLOUDFLARE_API_TOKEN": token}

        return {"token": token}

    async def validate_credentials(
        self,
        provider: ProviderType,
        token: str,
        account_id: str | None = None,
    ) -> ProviderValidationResult:
        """Validate provider credentials by making test API call.

        Args:
            provider: Provider type
            token: API token
            account_id: Optional account ID (required for Cloudflare)

        Returns:
            Validation result
        """
        try:
            if provider == ProviderType.DIGITALOCEAN:
                return await self._validate_digitalocean(token)
            elif provider == ProviderType.CLOUDFLARE:
                return await self._validate_cloudflare(token, account_id)
            else:
                return ProviderValidationResult(
                    is_valid=False,
                    provider=provider,
                    error_message=f"Unsupported provider: {provider}",
                )
        except Exception as e:
            logger.warning(f"Credential validation failed for {provider}: {e}")
            return ProviderValidationResult(
                is_valid=False,
                provider=provider,
                error_message=str(e),
            )

    async def _validate_digitalocean(self, token: str) -> ProviderValidationResult:
        """Validate DigitalOcean token.

        Args:
            token: DO API token

        Returns:
            Validation result
        """
        import httpx

        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.digitalocean.com/v2/account",
                headers={"Authorization": f"Bearer {token}"},
                timeout=10.0,
            )

            if response.status_code == 200:
                data = response.json()
                account = data.get("account", {})
                return ProviderValidationResult(
                    is_valid=True,
                    provider=ProviderType.DIGITALOCEAN,
                    account_info={
                        "email": account.get("email"),
                        "uuid": account.get("uuid"),
                        "status": account.get("status"),
                    },
                )
            elif response.status_code == 401:
                return ProviderValidationResult(
                    is_valid=False,
                    provider=ProviderType.DIGITALOCEAN,
                    error_message="Invalid API token",
                )
            else:
                return ProviderValidationResult(
                    is_valid=False,
                    provider=ProviderType.DIGITALOCEAN,
                    error_message=f"API error: {response.status_code}",
                )

    async def _validate_cloudflare(
        self,
        token: str,
        account_id: str | None,
    ) -> ProviderValidationResult:
        """Validate Cloudflare token.

        Args:
            token: CF API token
            account_id: CF account ID

        Returns:
            Validation result
        """
        import httpx

        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.cloudflare.com/client/v4/user/tokens/verify",
                headers={"Authorization": f"Bearer {token}"},
                timeout=10.0,
            )

            if response.status_code == 200:
                data = response.json()
                if data.get("success"):
                    return ProviderValidationResult(
                        is_valid=True,
                        provider=ProviderType.CLOUDFLARE,
                        account_info={
                            "account_id": account_id,
                            "status": data.get("result", {}).get("status"),
                        },
                    )

            return ProviderValidationResult(
                is_valid=False,
                provider=ProviderType.CLOUDFLARE,
                error_message="Invalid API token",
            )

    async def mark_invalid(
        self,
        user_id: str | UUID,
        provider: ProviderType,
    ) -> None:
        """Mark a credential as invalid (e.g., after failed API call).

        Args:
            user_id: User ID
            provider: Provider type
        """
        user_uuid = UUID(user_id) if isinstance(user_id, str) else user_id
        now = datetime.now(UTC)

        async with get_db_for_user(user_uuid) as conn:
            await conn.execute(
                """
                UPDATE provider_credentials
                SET is_valid = false, updated_at = $1
                WHERE user_id = $2 AND provider = $3
                """,
                now,
                user_uuid,
                provider.value,
            )

        logger.info(f"Marked {provider.value} credential as invalid for user {str(user_uuid)[:8]}...")


# Singleton instance
provider_service = ProviderService()
