"""
SBOM (Software Bill of Materials) Record Pydantic models.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class VulnerabilitySummary(BaseModel):
    """Summary of vulnerabilities by severity."""

    critical: int = Field(default=0, ge=0)
    high: int = Field(default=0, ge=0)
    medium: int = Field(default=0, ge=0)
    low: int = Field(default=0, ge=0)

    @property
    def total(self) -> int:
        """Total vulnerability count."""
        return self.critical + self.high + self.medium + self.low

    @property
    def has_critical(self) -> bool:
        """Check if any critical vulnerabilities exist."""
        return self.critical > 0


class SBOMRecordBase(BaseModel):
    """Base SBOM record model."""

    deployment_id: UUID = Field(..., description="Associated deployment ID")
    sbom_s3_key: str = Field(..., description="S3 key for full SBOM JSON")
    package_count: int | None = Field(default=None, ge=0, description="Number of packages in SBOM")
    vulnerability_summary: VulnerabilitySummary | None = Field(
        default=None, description="Vulnerability counts by severity"
    )


class SBOMRecordCreate(SBOMRecordBase):
    """Model for creating an SBOM record."""

    pass


class SBOMRecord(SBOMRecordBase):
    """Full SBOM record model."""

    id: UUID = Field(..., description="Unique record identifier")
    created_at: datetime = Field(..., description="Creation timestamp")

    model_config = {"from_attributes": True}


class SBOMDownloadResponse(BaseModel):
    """Response for SBOM download request."""

    download_url: str = Field(..., description="Signed URL for SBOM download (expires in 1 hour)")
    format: str = Field(default="spdx-json", description="SBOM format (spdx-json, cyclonedx-json)")
    package_count: int | None = None
    vulnerability_summary: VulnerabilitySummary | None = None


class PackageInfo(BaseModel):
    """Individual package information from SBOM."""

    name: str = Field(..., description="Package name")
    version: str = Field(..., description="Package version")
    license: str | None = Field(default=None, description="Package license")
    ecosystem: str | None = Field(default=None, description="Package ecosystem (npm, pypi, etc.)")
