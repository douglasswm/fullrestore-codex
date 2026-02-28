"""
Repository groups API.
T106 [US2] - CRUD operations for repository groups, member management.
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from src.api.middleware.auth import CurrentUser
from src.exceptions import NotFoundError
from src.models.deployment import BatchDeploymentResponse
from src.models.repository_group import (
    RepositoryGroup,
    RepositoryGroupCreate,
    RepositoryGroupList,
    RepositoryGroupUpdate,
    RepositoryGroupWithMembers,
)
from src.services.group_service import group_service

router = APIRouter(prefix="/groups", tags=["groups"])


class AddMemberRequest(BaseModel):
    """Request to add a repository to a group."""

    repository_id: str


class DeployGroupRequest(BaseModel):
    """Request to deploy all repositories in a group."""

    provider: str
    provider_credentials: dict[str, str]


# =============================================================================
# Group CRUD
# =============================================================================


@router.get("", response_model=RepositoryGroupList)
async def list_groups(user: CurrentUser) -> RepositoryGroupList:
    """List all repository groups for the authenticated user."""
    groups = await group_service.list_groups(user.user_id)
    return RepositoryGroupList(groups=groups, total=len(groups))


@router.post("", response_model=RepositoryGroup, status_code=status.HTTP_201_CREATED)
async def create_group(
    user: CurrentUser,
    request: RepositoryGroupCreate,
) -> RepositoryGroup:
    """Create a new repository group."""
    try:
        return await group_service.create_group(
            user_id=user.user_id,
            name=request.name,
            repository_ids=request.repository_ids,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e


@router.get("/{group_id}", response_model=RepositoryGroupWithMembers)
async def get_group(
    user: CurrentUser,
    group_id: str,
) -> RepositoryGroupWithMembers:
    """Get a specific group with its member repository IDs."""
    try:
        return await group_service.get_group_with_members(
            user_id=user.user_id,
            group_id=group_id,
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e


@router.patch("/{group_id}", response_model=RepositoryGroup)
async def update_group(
    user: CurrentUser,
    group_id: str,
    request: RepositoryGroupUpdate,
) -> RepositoryGroup:
    """Update a group's name and/or members."""
    try:
        return await group_service.update_group(
            user_id=user.user_id,
            group_id=group_id,
            name=request.name,
            repository_ids=request.repository_ids,
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(
    user: CurrentUser,
    group_id: str,
) -> None:
    """Delete a repository group."""
    try:
        await group_service.delete_group(
            user_id=user.user_id,
            group_id=group_id,
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e


# =============================================================================
# Group Members
# =============================================================================


@router.post("/{group_id}/members", response_model=RepositoryGroup)
async def add_member(
    user: CurrentUser,
    group_id: str,
    request: AddMemberRequest,
) -> RepositoryGroup:
    """Add a repository to a group."""
    try:
        return await group_service.add_repository(
            user_id=user.user_id,
            group_id=group_id,
            repository_id=request.repository_id,
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e


@router.delete("/{group_id}/members/{repository_id}", response_model=RepositoryGroup)
async def remove_member(
    user: CurrentUser,
    group_id: str,
    repository_id: str,
) -> RepositoryGroup:
    """Remove a repository from a group."""
    try:
        return await group_service.remove_repository(
            user_id=user.user_id,
            group_id=group_id,
            repository_id=repository_id,
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e


# =============================================================================
# Group Deployment
# =============================================================================


@router.post("/{group_id}/deploy", response_model=BatchDeploymentResponse)
async def deploy_group(
    user: CurrentUser,
    group_id: str,
    request: DeployGroupRequest,
) -> BatchDeploymentResponse:
    """Deploy all repositories in a group.

    This creates a batch deployment for all repositories in the group,
    deploying them in parallel to the specified provider.
    """
    try:
        # Get GitHub access token from user's auth (would be stored in DB in production)
        # For now, assume it's passed via headers or stored with user
        access_token = getattr(user, "github_access_token", None) or ""

        result = await group_service.deploy_group(
            user_id=user.user_id,
            group_id=group_id,
            provider=request.provider,
            provider_credentials=request.provider_credentials,
            access_token=access_token,
        )

        return result
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
