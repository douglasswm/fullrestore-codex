"""
Repository Group Pydantic models for organizing repositories.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class RepositoryGroupBase(BaseModel):
    """Base repository group model."""

    name: str = Field(..., min_length=1, max_length=100, description="Group name")


class RepositoryGroupCreate(RepositoryGroupBase):
    """Model for creating a new repository group."""

    repository_ids: list[UUID] | None = Field(default=None, description="Initial repository IDs to add")


class RepositoryGroupUpdate(BaseModel):
    """Model for updating a repository group."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    repository_ids: list[UUID] | None = Field(default=None, description="Replace all members with these repository IDs")


class RepositoryGroup(RepositoryGroupBase):
    """Full repository group model."""

    id: UUID = Field(..., description="Unique group identifier")
    user_id: UUID = Field(..., description="Owner user ID")
    repository_count: int = Field(default=0, description="Number of repositories in group")
    created_at: datetime = Field(..., description="Creation timestamp")

    model_config = {"from_attributes": True}


class RepositoryGroupWithMembers(RepositoryGroup):
    """Repository group with member repository IDs."""

    repository_ids: list[UUID] = Field(default_factory=list, description="Member repository IDs")


class RepositoryGroupList(BaseModel):
    """List of repository groups."""

    groups: list[RepositoryGroup]
    total: int = Field(..., description="Total number of groups")
