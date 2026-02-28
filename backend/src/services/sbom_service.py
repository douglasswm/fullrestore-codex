"""
SBOM (Software Bill of Materials) service for storage and retrieval.
T182 [US - Security Pipeline]
"""

import logging
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from src.config.database import get_async_pool
from src.config.s3 import get_s3_client
from src.config.settings import get_settings
from src.models.sbom_record import SBOMDownloadResponse, SBOMRecord, VulnerabilitySummary

logger = logging.getLogger(__name__)


class SBOMService:
    """Service for storing and retrieving SBOMs."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.s3_client = get_s3_client()
        self.bucket = self.settings.s3_bucket_sboms

    def _to_str(self, deployment_id: str | UUID) -> str:
        """Convert deployment_id to string."""
        return str(deployment_id) if isinstance(deployment_id, UUID) else deployment_id

    def _generate_s3_key(self, deployment_id: str | UUID) -> str:
        """Generate S3 key for SBOM storage."""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        return f"sboms/{deployment_id}/{timestamp}.json"

    async def store_sbom(
        self,
        deployment_id: str | UUID,
        sbom_json: dict[str, Any],
        vulnerability_summary: VulnerabilitySummary | None = None,
    ) -> str:
        """
        Store an SBOM in S3 and record metadata in PostgreSQL.

        Args:
            deployment_id: The deployment this SBOM is associated with.
            sbom_json: The SBOM in SPDX JSON format.
            vulnerability_summary: Optional vulnerability counts.

        Returns:
            The S3 key where the SBOM was stored.
        """
        # Upload to S3
        s3_key = self._generate_s3_key(deployment_id)
        await self.s3_client.upload_json(self.bucket, s3_key, sbom_json)

        # Count packages
        packages = sbom_json.get("packages", [])
        package_count = len(packages)

        # Store metadata in PostgreSQL
        pool = await get_async_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO sbom_records (
                    deployment_id, sbom_s3_key, package_count,
                    vuln_critical, vuln_high, vuln_medium, vuln_low,
                    created_at
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, NOW())
                ON CONFLICT (deployment_id) DO UPDATE SET
                    sbom_s3_key = EXCLUDED.sbom_s3_key,
                    package_count = EXCLUDED.package_count,
                    vuln_critical = EXCLUDED.vuln_critical,
                    vuln_high = EXCLUDED.vuln_high,
                    vuln_medium = EXCLUDED.vuln_medium,
                    vuln_low = EXCLUDED.vuln_low,
                    created_at = NOW()
                """,
                self._to_str(deployment_id),
                s3_key,
                package_count,
                vulnerability_summary.critical if vulnerability_summary else 0,
                vulnerability_summary.high if vulnerability_summary else 0,
                vulnerability_summary.medium if vulnerability_summary else 0,
                vulnerability_summary.low if vulnerability_summary else 0,
            )

        logger.info(f"Stored SBOM for deployment {deployment_id}: {package_count} packages, key={s3_key}")
        return s3_key

    async def get_sbom(
        self, deployment_id: str | UUID, expires_in: timedelta = timedelta(hours=1)
    ) -> SBOMDownloadResponse | None:
        """
        Get a presigned URL for downloading the SBOM.

        Args:
            deployment_id: The deployment ID.
            expires_in: How long the presigned URL should be valid.

        Returns:
            SBOMDownloadResponse with presigned URL, or None if not found.
        """
        pool = await get_async_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT sbom_s3_key, package_count,
                       vuln_critical, vuln_high, vuln_medium, vuln_low
                FROM sbom_records
                WHERE deployment_id = $1
                ORDER BY created_at DESC
                LIMIT 1
                """,
                self._to_str(deployment_id),
            )

        if not row:
            return None

        s3_key = row["sbom_s3_key"]

        # Check if object exists in S3
        if not await self.s3_client.object_exists(self.bucket, s3_key):
            logger.warning(f"SBOM record exists but S3 object missing: {s3_key}")
            return None

        # Generate presigned URL
        download_url = await self.s3_client.generate_presigned_url(self.bucket, s3_key, expires_in=expires_in)

        vulnerability_summary = VulnerabilitySummary(
            critical=row["vuln_critical"] or 0,
            high=row["vuln_high"] or 0,
            medium=row["vuln_medium"] or 0,
            low=row["vuln_low"] or 0,
        )

        return SBOMDownloadResponse(
            download_url=download_url,
            format="spdx-json",
            package_count=row["package_count"],
            vulnerability_summary=vulnerability_summary,
        )

    async def get_sbom_record(self, deployment_id: str | UUID) -> SBOMRecord | None:
        """
        Get SBOM record metadata without presigned URL.

        Args:
            deployment_id: The deployment ID.

        Returns:
            SBOMRecord or None if not found.
        """
        pool = await get_async_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT id, deployment_id, sbom_s3_key, package_count,
                       vuln_critical, vuln_high, vuln_medium, vuln_low, created_at
                FROM sbom_records
                WHERE deployment_id = $1
                ORDER BY created_at DESC
                LIMIT 1
                """,
                self._to_str(deployment_id),
            )

        if not row:
            return None

        return SBOMRecord(
            id=UUID(str(row["id"])),
            deployment_id=UUID(str(row["deployment_id"])),
            sbom_s3_key=row["sbom_s3_key"],
            package_count=row["package_count"],
            vulnerability_summary=VulnerabilitySummary(
                critical=row["vuln_critical"] or 0,
                high=row["vuln_high"] or 0,
                medium=row["vuln_medium"] or 0,
                low=row["vuln_low"] or 0,
            ),
            created_at=row["created_at"],
        )

    async def delete_sbom(self, deployment_id: str | UUID) -> bool:
        """
        Delete SBOM for a deployment.

        Args:
            deployment_id: The deployment ID.

        Returns:
            True if deleted, False if not found.
        """
        deployment_id_str = self._to_str(deployment_id)
        pool = await get_async_pool()
        async with pool.acquire() as conn:
            # Get the S3 key first
            row = await conn.fetchrow(
                "SELECT sbom_s3_key FROM sbom_records WHERE deployment_id = $1",
                deployment_id_str,
            )

            if not row:
                return False

            # Delete from S3
            try:
                await self.s3_client.delete_object(self.bucket, row["sbom_s3_key"])
            except Exception as e:
                logger.warning(f"Failed to delete SBOM from S3: {e}")

            # Delete from database
            await conn.execute(
                "DELETE FROM sbom_records WHERE deployment_id = $1",
                deployment_id_str,
            )

        return True

    async def cleanup_orphaned_sboms(self, days_old: int = 30) -> int:
        """
        Clean up SBOM records older than specified days.

        Args:
            days_old: Delete records older than this many days.

        Returns:
            Number of records deleted.
        """
        pool = await get_async_pool()
        async with pool.acquire() as conn:
            # Get old records
            rows = await conn.fetch(
                """
                SELECT sbom_s3_key FROM sbom_records
                WHERE created_at < NOW() - INTERVAL '%s days'
                """,
                days_old,
            )

            # Delete from S3
            for row in rows:
                try:
                    await self.s3_client.delete_object(self.bucket, row["sbom_s3_key"])
                except Exception as e:
                    logger.warning(f"Failed to delete old SBOM from S3: {e}")

            # Delete from database
            result = await conn.execute(
                "DELETE FROM sbom_records WHERE created_at < NOW() - INTERVAL '%s days'",
                days_old,
            )

        deleted_count = int(result.split()[-1]) if result else 0
        logger.info(f"Cleaned up {deleted_count} old SBOM records")
        return deleted_count


_sbom_service: SBOMService | None = None


def get_sbom_service() -> SBOMService:
    """Get singleton SBOM service instance."""
    global _sbom_service
    if _sbom_service is None:
        _sbom_service = SBOMService()
    return _sbom_service
