"""
User Pydantic models.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, HttpUrl


class UserQuota(BaseModel):
    """User resource quota limits."""

    max_deployments: int = Field(default=10, description="Maximum number of deployments")
    max_repositories: int = Field(default=50, description="Maximum number of connected repositories")
    max_concurrent_deployments: int = Field(default=3, description="Maximum concurrent deployments")


class UserBase(BaseModel):
    """Base user model with common fields."""

    github_id: int = Field(..., description="GitHub user ID")
    github_username: str = Field(..., min_length=1, max_length=39, description="GitHub username")
    email: EmailStr | None = Field(default=None, description="User email address")
    avatar_url: HttpUrl | None = Field(default=None, description="GitHub avatar URL")


class UserCreate(UserBase):
    """Model for creating a new user."""

    pass


class UserUpdate(BaseModel):
    """Model for updating user fields."""

    email: EmailStr | None = None
    avatar_url: HttpUrl | None = None
    quota_max_deployments: int | None = None
    quota_max_repositories: int | None = None
    quota_max_concurrent_deployments: int | None = None


class User(UserBase):
    """Full user model with all fields."""

    id: UUID = Field(..., description="Unique user identifier")
    quota_max_deployments: int = Field(default=10)
    quota_max_repositories: int = Field(default=50)
    quota_max_concurrent_deployments: int = Field(default=3)
    created_at: datetime = Field(..., description="Account creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    model_config = {"from_attributes": True}

    @property
    def quota(self) -> UserQuota:
        """Get user's quota limits."""
        return UserQuota(
            max_deployments=self.quota_max_deployments,
            max_repositories=self.quota_max_repositories,
            max_concurrent_deployments=self.quota_max_concurrent_deployments,
        )


class UserPublic(BaseModel):
    """Public user information (for API responses)."""

    id: UUID
    github_username: str
    avatar_url: HttpUrl | None = None

    model_config = {"from_attributes": True}
