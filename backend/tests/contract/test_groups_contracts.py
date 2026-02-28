"""
Contract tests for groups endpoints.
T099 [US2] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.models.repository_group import (
    RepositoryGroup,
    RepositoryGroupCreate,
    RepositoryGroupList,
    RepositoryGroupUpdate,
    RepositoryGroupWithMembers,
)


class TestRepositoryGroupSchemas:
    """Test RepositoryGroup Pydantic schema contracts."""

    def test_repository_group_create_valid(self) -> None:
        """Valid RepositoryGroupCreate should pass validation."""
        group = RepositoryGroupCreate(
            name="Frontend Apps",
        )

        assert group.name == "Frontend Apps"
        assert group.repository_ids is None

    def test_repository_group_create_with_repos(self) -> None:
        """RepositoryGroupCreate should accept initial repository IDs."""
        repo_ids = [uuid4(), uuid4(), uuid4()]

        group = RepositoryGroupCreate(
            name="API Services",
            repository_ids=repo_ids,
        )

        assert group.name == "API Services"
        assert len(group.repository_ids) == 3

    def test_repository_group_create_name_required(self) -> None:
        """Group name is required."""
        with pytest.raises(ValidationError):
            RepositoryGroupCreate(name="")

    def test_repository_group_create_name_max_length(self) -> None:
        """Group name should have max length of 100."""
        with pytest.raises(ValidationError):
            RepositoryGroupCreate(name="a" * 101)

    def test_repository_group_update_partial(self) -> None:
        """RepositoryGroupUpdate should allow partial updates."""
        update = RepositoryGroupUpdate(name="New Name")

        assert update.name == "New Name"
        assert update.repository_ids is None

    def test_repository_group_update_repos_only(self) -> None:
        """RepositoryGroupUpdate can update only repository members."""
        repo_ids = [uuid4(), uuid4()]

        update = RepositoryGroupUpdate(repository_ids=repo_ids)

        assert update.name is None
        assert len(update.repository_ids) == 2


class TestRepositoryGroupResponse:
    """Test RepositoryGroup response schema."""

    def test_repository_group_structure(self) -> None:
        """RepositoryGroup should have required fields."""
        fields = set(RepositoryGroup.model_fields.keys())

        required_fields = {"id", "user_id", "name", "repository_count", "created_at"}
        assert required_fields.issubset(fields)

    def test_repository_group_from_attributes(self) -> None:
        """RepositoryGroup should support from_attributes for ORM."""
        group = RepositoryGroup(
            id=uuid4(),
            user_id=uuid4(),
            name="Test Group",
            repository_count=5,
            created_at=datetime.utcnow(),
        )

        assert group.name == "Test Group"
        assert group.repository_count == 5

    def test_repository_group_default_count(self) -> None:
        """Repository count should default to 0."""
        group = RepositoryGroup(
            id=uuid4(),
            user_id=uuid4(),
            name="Empty Group",
            created_at=datetime.utcnow(),
        )

        assert group.repository_count == 0


class TestRepositoryGroupWithMembers:
    """Test RepositoryGroupWithMembers schema."""

    def test_group_with_members_structure(self) -> None:
        """RepositoryGroupWithMembers should extend RepositoryGroup."""
        fields = set(RepositoryGroupWithMembers.model_fields.keys())

        # Should have all base fields plus repository_ids
        base_fields = {"id", "user_id", "name", "repository_count", "created_at"}
        assert base_fields.issubset(fields)
        assert "repository_ids" in fields

    def test_group_with_members_valid(self) -> None:
        """RepositoryGroupWithMembers should include member IDs."""
        repo_ids = [uuid4(), uuid4(), uuid4()]

        group = RepositoryGroupWithMembers(
            id=uuid4(),
            user_id=uuid4(),
            name="Test Group",
            repository_count=3,
            repository_ids=repo_ids,
            created_at=datetime.utcnow(),
        )

        assert len(group.repository_ids) == 3
        assert group.repository_count == 3

    def test_group_with_members_empty(self) -> None:
        """RepositoryGroupWithMembers can have empty member list."""
        group = RepositoryGroupWithMembers(
            id=uuid4(),
            user_id=uuid4(),
            name="Empty Group",
            repository_count=0,
            repository_ids=[],
            created_at=datetime.utcnow(),
        )

        assert len(group.repository_ids) == 0


class TestRepositoryGroupList:
    """Test RepositoryGroupList schema."""

    def test_repository_group_list_structure(self) -> None:
        """RepositoryGroupList should have groups and total."""
        fields = set(RepositoryGroupList.model_fields.keys())

        assert "groups" in fields
        assert "total" in fields

    def test_repository_group_list_valid(self) -> None:
        """RepositoryGroupList should contain list of groups."""
        groups = [
            RepositoryGroup(
                id=uuid4(),
                user_id=uuid4(),
                name=f"Group {i}",
                repository_count=i,
                created_at=datetime.utcnow(),
            )
            for i in range(3)
        ]

        group_list = RepositoryGroupList(groups=groups, total=3)

        assert len(group_list.groups) == 3
        assert group_list.total == 3

    def test_repository_group_list_empty(self) -> None:
        """RepositoryGroupList can be empty."""
        group_list = RepositoryGroupList(groups=[], total=0)

        assert len(group_list.groups) == 0
        assert group_list.total == 0


class TestGroupAPIContracts:
    """Test groups API endpoint contracts."""

    def test_list_groups_response_structure(self) -> None:
        """GET /api/groups should return RepositoryGroupList."""
        group_list = RepositoryGroupList(groups=[], total=0)

        assert hasattr(group_list, "groups")
        assert hasattr(group_list, "total")

    def test_create_group_request_structure(self) -> None:
        """POST /api/groups should accept RepositoryGroupCreate."""
        create_request = RepositoryGroupCreate(name="New Group")

        assert hasattr(create_request, "name")
        assert hasattr(create_request, "repository_ids")

    def test_get_group_response_structure(self) -> None:
        """GET /api/groups/{id} should return RepositoryGroupWithMembers."""
        group = RepositoryGroupWithMembers(
            id=uuid4(),
            user_id=uuid4(),
            name="Test",
            repository_count=0,
            repository_ids=[],
            created_at=datetime.utcnow(),
        )

        assert hasattr(group, "repository_ids")

    def test_update_group_request_structure(self) -> None:
        """PATCH /api/groups/{id} should accept RepositoryGroupUpdate."""
        update_request = RepositoryGroupUpdate(name="Updated Name")

        assert hasattr(update_request, "name")
        assert hasattr(update_request, "repository_ids")

    def test_add_member_request_structure(self) -> None:
        """POST /api/groups/{id}/members should accept repository_id."""
        # This is typically a simple body with repository_id
        # Validate that the group update mechanism supports this
        repo_id = uuid4()
        existing_ids = [uuid4()]

        update = RepositoryGroupUpdate(repository_ids=[*existing_ids, repo_id])

        assert repo_id in update.repository_ids

    def test_remove_member_response_structure(self) -> None:
        """DELETE /api/groups/{id}/members/{repo_id} should return updated group."""
        # After removing a member, should return the updated group
        group = RepositoryGroup(
            id=uuid4(),
            user_id=uuid4(),
            name="Test",
            repository_count=2,  # One less after removal
            created_at=datetime.utcnow(),
        )

        assert group.repository_count == 2


class TestGroupDeploymentContracts:
    """Test group deployment endpoint contracts."""

    def test_deploy_group_request_structure(self) -> None:
        """POST /api/groups/{id}/deploy should accept provider and credentials."""
        # The request should include:
        # - provider: str
        # - provider_credentials: dict (encrypted)
        # - Optional overrides (region, tier, etc.)

        from src.models.deployment import DeploymentCreate

        # Each repo in group becomes a deployment
        deployment = DeploymentCreate(
            repository_id=uuid4(),
            provider="digitalocean",
            region="nyc1",
        )

        assert deployment.provider == "digitalocean"

    def test_deploy_group_response_structure(self) -> None:
        """POST /api/groups/{id}/deploy should return batch deployment result."""
        from src.models.deployment import BatchDeploymentResponse

        response = BatchDeploymentResponse(
            deployment_ids=[uuid4(), uuid4(), uuid4()],
            failed=[],
        )

        assert len(response.deployment_ids) == 3
        assert len(response.failed) == 0

    def test_deploy_group_partial_failure_response(self) -> None:
        """Deploy group should report partial failures."""
        from src.models.deployment import BatchDeploymentResponse

        response = BatchDeploymentResponse(
            deployment_ids=[uuid4(), uuid4()],
            failed=[
                {"repository_id": str(uuid4()), "error": "Quota exceeded"},
            ],
        )

        assert len(response.deployment_ids) == 2
        assert len(response.failed) == 1
        assert "Quota exceeded" in response.failed[0]["error"]
