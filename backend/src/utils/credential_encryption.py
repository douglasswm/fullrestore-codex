"""Utility for encrypting credentials in Celery task payloads and storage."""

import base64
import json
from functools import lru_cache

from cryptography.fernet import Fernet

from src.config.settings import get_settings


@lru_cache
def get_fernet() -> Fernet:
    """Get cached Fernet cipher using settings key.

    The Fernet instance is cached since the encryption key doesn't change
    during application lifetime.
    """
    settings = get_settings()
    key_bytes = settings.credential_encryption_key.encode()
    fernet_key = base64.urlsafe_b64encode(key_bytes)
    return Fernet(fernet_key)


def encrypt_credentials(credentials: dict[str, str]) -> str:
    """Encrypt credentials dict for Celery payload.

    Args:
        credentials: Dictionary of credential key-value pairs

    Returns:
        Encrypted string safe for Celery/Redis transport
    """
    json_bytes = json.dumps(credentials).encode()
    return get_fernet().encrypt(json_bytes).decode()


def decrypt_credentials(encrypted: str) -> dict[str, str]:
    """Decrypt credentials from Celery payload.

    Args:
        encrypted: Encrypted credential string

    Returns:
        Decrypted credentials dictionary
    """
    json_bytes = get_fernet().decrypt(encrypted.encode())
    result: dict[str, str] = json.loads(json_bytes.decode())
    return result


def encrypt_token(token: str) -> bytes:
    """Encrypt a single token for storage.

    Args:
        token: Plain text token

    Returns:
        Encrypted token bytes
    """
    return get_fernet().encrypt(token.encode())


def decrypt_token(encrypted_token: bytes) -> str:
    """Decrypt a stored token.

    Args:
        encrypted_token: Encrypted token bytes

    Returns:
        Plain text token
    """
    return get_fernet().decrypt(encrypted_token).decode()
