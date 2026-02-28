"""
S3 client configuration for Terraform state, SBOMs, and exports.
Supports both AWS S3 and S3-compatible storage (MinIO).
"""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import aioboto3
from botocore.config import Config

from src.config.settings import get_settings


class S3Client:
    """Async S3 client for file storage operations."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._session = aioboto3.Session()
        self._config = Config(
            signature_version="s3v4",
            retries={"max_attempts": 3, "mode": "standard"},
        )

    @asynccontextmanager
    async def _get_client(self) -> AsyncGenerator[Any, None]:
        """Get an async S3 client context manager."""
        async with self._session.client(
            "s3",
            endpoint_url=self.settings.s3_endpoint_url,
            aws_access_key_id=self.settings.s3_access_key,
            aws_secret_access_key=self.settings.s3_secret_key,
            region_name=self.settings.s3_region,
            config=self._config,
        ) as client:
            yield client

    async def ensure_buckets_exist(self) -> None:
        """Create required buckets if they don't exist."""
        buckets = [
            self.settings.s3_bucket_tfstate,
            self.settings.s3_bucket_sboms,
            self.settings.s3_bucket_exports,
        ]

        async with self._get_client() as client:
            for bucket in buckets:
                try:
                    await client.head_bucket(Bucket=bucket)
                except Exception:
                    await client.create_bucket(Bucket=bucket)

    async def upload_json(self, bucket: str, key: str, data: dict[str, Any]) -> str:
        """Upload JSON data to S3."""
        async with self._get_client() as client:
            await client.put_object(
                Bucket=bucket,
                Key=key,
                Body=json.dumps(data, indent=2),
                ContentType="application/json",
            )
        return key

    async def upload_bytes(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        """Upload raw bytes to S3."""
        async with self._get_client() as client:
            await client.put_object(
                Bucket=bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
        return key

    async def download_json(self, bucket: str, key: str) -> dict[str, Any]:
        """Download and parse JSON data from S3."""
        async with self._get_client() as client:
            response = await client.get_object(Bucket=bucket, Key=key)
            async with response["Body"] as stream:
                content = await stream.read()
            return json.loads(content)

    async def download_bytes(self, bucket: str, key: str) -> bytes:
        """Download raw bytes from S3."""
        async with self._get_client() as client:
            response = await client.get_object(Bucket=bucket, Key=key)
            async with response["Body"] as stream:
                return await stream.read()

    async def delete_object(self, bucket: str, key: str) -> None:
        """Delete an object from S3."""
        async with self._get_client() as client:
            await client.delete_object(Bucket=bucket, Key=key)

    async def generate_presigned_url(
        self,
        bucket: str,
        key: str,
        expires_in: timedelta = timedelta(hours=1),
        method: str = "get_object",
    ) -> str:
        """Generate a presigned URL for object access."""
        async with self._get_client() as client:
            url = await client.generate_presigned_url(
                method,
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=int(expires_in.total_seconds()),
            )
            return str(url)

    async def list_objects(self, bucket: str, prefix: str = "", max_keys: int = 1000) -> list[dict[str, Any]]:
        """List objects in a bucket with optional prefix."""
        async with self._get_client() as client:
            response = await client.list_objects_v2(
                Bucket=bucket,
                Prefix=prefix,
                MaxKeys=max_keys,
            )
            return response.get("Contents", [])

    async def object_exists(self, bucket: str, key: str) -> bool:
        """Check if an object exists in S3."""
        async with self._get_client() as client:
            try:
                await client.head_object(Bucket=bucket, Key=key)
                return True
            except Exception:
                return False


# Terraform state specific operations
class TerraformStateStore:
    """Terraform state storage operations."""

    def __init__(self, s3_client: S3Client) -> None:
        self.s3 = s3_client
        self.settings = get_settings()

    def _state_key(self, deployment_id: str) -> str:
        """Generate S3 key for terraform state."""
        return f"states/{deployment_id}/terraform.tfstate"

    def _plan_key(self, deployment_id: str) -> str:
        """Generate S3 key for terraform plan."""
        return f"plans/{deployment_id}/terraform.tfplan"

    async def save_state(self, deployment_id: str, state: dict[str, Any]) -> str:
        """Save Terraform state to S3."""
        key = self._state_key(deployment_id)
        await self.s3.upload_json(self.settings.s3_bucket_tfstate, key, state)
        return key

    async def load_state(self, deployment_id: str) -> dict[str, Any] | None:
        """Load Terraform state from S3."""
        key = self._state_key(deployment_id)
        if await self.s3.object_exists(self.settings.s3_bucket_tfstate, key):
            return await self.s3.download_json(self.settings.s3_bucket_tfstate, key)
        return None

    async def save_plan(self, deployment_id: str, plan_bytes: bytes) -> str:
        """Save Terraform plan to S3."""
        key = self._plan_key(deployment_id)
        await self.s3.upload_bytes(
            self.settings.s3_bucket_tfstate,
            key,
            plan_bytes,
            content_type="application/octet-stream",
        )
        return key


# Singleton instances
_s3_client: S3Client | None = None
_tfstate_store: TerraformStateStore | None = None


def get_s3_client() -> S3Client:
    """Get singleton S3 client instance."""
    global _s3_client
    if _s3_client is None:
        _s3_client = S3Client()
    return _s3_client


def get_tfstate_store() -> TerraformStateStore:
    """Get singleton Terraform state store instance."""
    global _tfstate_store
    if _tfstate_store is None:
        _tfstate_store = TerraformStateStore(get_s3_client())
    return _tfstate_store
