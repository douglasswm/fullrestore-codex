"""
Repository Pydantic models.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DetectedEnvVar(BaseModel):
    """Environment variable detected from repository analysis."""

    name: str = Field(..., description="Environment variable name")
    required: bool = Field(default=True, description="Whether the variable is required")
    is_secret: bool = Field(default=False, description="Whether the variable contains sensitive data")
    default_value: str | None = Field(default=None, description="Default value if detected")


class RepositoryBase(BaseModel):
    """Base repository model."""

    github_repo_id: int = Field(..., description="GitHub repository ID")
    github_full_name: str = Field(..., description="Full repository name (owner/repo)")
    default_branch: str = Field(default="main", description="Default branch name")


class RepositoryCreate(RepositoryBase):
    """Model for creating a new repository connection."""

    pass


class RepositoryUpdate(BaseModel):
    """Model for updating repository fields."""

    default_branch: str | None = None
    project_type: str | None = None
    detected_env_vars: list[DetectedEnvVar] | None = None


class Repository(RepositoryBase):
    """Full repository model with all fields."""

    id: UUID = Field(..., description="Unique repository identifier")
    user_id: UUID = Field(..., description="Owner user ID")
    project_type: str | None = Field(default=None, description="Detected project type")
    detected_env_vars: list[DetectedEnvVar] | None = Field(default=None, description="Detected environment variables")
    last_analyzed_at: datetime | None = Field(default=None, description="Last analysis timestamp")
    created_at: datetime = Field(..., description="Connection timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    model_config = {"from_attributes": True}


class RepositoryList(BaseModel):
    """Paginated list of repositories."""

    repositories: list[Repository]
    total: int = Field(..., description="Total number of repositories")
    page: int = Field(default=1, ge=1)
    per_page: int = Field(default=20, ge=1, le=100)
