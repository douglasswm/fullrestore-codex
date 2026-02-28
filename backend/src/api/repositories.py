"""
Repositories API router.
T060 [US1] - Repository listing and analysis endpoints.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from src.api.middleware.auth import AuthenticatedUser, get_current_user
from src.api.middleware.rate_limit import AnalysisRateLimit
from src.models.deployment_intent import (
    DeploymentMode,
    DetectedService,
    EnvVarClassification,
)
from src.models.project_type import ProjectType
from src.models.repository import Repository
from src.services.analysis_service import AnalysisResult, analysis_service
from src.services.github_service import github_service

router = APIRouter(prefix="/repositories", tags=["repositories"])
logger = logging.getLogger(__name__)

# Error message for unimplemented GitHub integration
GITHUB_NOT_CONFIGURED_MSG = "GitHub App not installed. Please install the GitHub App to access repositories."


class RepositoryResponse(BaseModel):
    """Repository information response."""

    id: int
    uuid: str | None = None  # Database primary key (UUID) for API operations like chat
    full_name: str
    name: str
    owner: str
    default_branch: str
    private: bool
    html_url: str
    description: str | None = None


class RepositoryListResponse(BaseModel):
    """Paginated list of repositories."""

    repositories: list[RepositoryResponse]
    total: int
    page: int
    per_page: int
    has_more: bool


class AnalysisResponse(BaseModel):
    """Repository analysis response."""

    project_type: ProjectType
    detected_env_vars: list[str]
    package_manager: str
    node_version: str | None = None
    framework_version: str | None = None
    build_command: str | None = None
    output_directory: str | None = None
    has_database: bool = False
    has_docker: bool = False
    has_typescript: bool = False
    recommended_tier: str = "starter"


class AsyncAnalysisResponse(BaseModel):
    """Response for async analysis request."""

    task_id: str
    status: str
    message: str


# =============================================================================
# Multi-Service Scan Response Models (Phase 5)
# =============================================================================


class DetectedEnvVarResponse(BaseModel):
    """Response model for detected environment variable."""

    key: str
    classification: EnvVarClassification
    default_value: str | None = None
    source_file: str | None = None
    source_line: int | None = None
    is_required: bool = True


class DetectedServiceResponse(BaseModel):
    """Response model for a detected service."""

    name: str
    source_dir: str
    project_type: ProjectType
    framework: str | None = None
    build_command: str | None = None
    start_command: str | None = None
    output_directory: str | None = None
    deployment_mode: DeploymentMode
    dockerfile_path: str | None = None
    exposed_port: int | None = None
    detected_env_vars: list[DetectedEnvVarResponse] = []
    is_static: bool = False

    @classmethod
    def from_detected(cls, service: DetectedService) -> "DetectedServiceResponse":
        """Create response from DetectedService model."""
        return cls(
            name=service.name,
            source_dir=service.source_dir,
            project_type=service.project_type,
            framework=service.framework,
            build_command=service.build_command,
            start_command=service.start_command,
            output_directory=service.output_directory,
            deployment_mode=service.deployment_mode,
            dockerfile_path=service.dockerfile_path,
            exposed_port=service.exposed_port,
            detected_env_vars=[
                DetectedEnvVarResponse(
                    key=ev.key,
                    classification=ev.classification,
                    default_value=ev.default_value,
                    source_file=ev.source_file,
                    source_line=ev.source_line,
                    is_required=ev.is_required,
                )
                for ev in service.detected_env_vars
            ],
            is_static=service.is_static,
        )


class MonorepoAnalysisResponse(BaseModel):
    """Response model for monorepo/multi-service scan."""

    is_monorepo: bool
    workspace_type: str | None = None
    services: list[DetectedServiceResponse]
    shared_env_vars: list[DetectedEnvVarResponse] = []


@router.get("", response_model=RepositoryListResponse)
async def list_repositories(
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(30, ge=1, le=100, description="Items per page"),
    refresh: bool = Query(False, description="Force refresh from GitHub"),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> RepositoryListResponse:
    """List repositories for the current user.

    Returns cached repositories from database. Use ?refresh=true to
    sync latest from GitHub.
    """
    from src.services.repository_service import repository_service

    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub username not available. Please re-authenticate.",
        )

    # Resolve to database UUID
    db_user_id = await current_user.get_db_user_id()
    if not db_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User not found. Please re-authenticate.",
        )

    # Check if we need to sync from GitHub
    needs_sync = refresh or not await repository_service.has_repositories(db_user_id)

    if needs_sync:
        try:
            # Find the installation for this user
            installation = await github_service.get_installation_for_user(current_user.github_username)

            if installation:
                installation_id = installation["id"]

                # Fetch all repositories from GitHub for sync (up to 100)
                repos, _ = await github_service.list_installation_repos(
                    installation_id=installation_id,
                    page=1,
                    per_page=100,  # Get all for sync
                )

                # Sync to database
                await repository_service.sync_repositories(db_user_id, repos)
                logger.info(f"Synced {len(repos)} repositories for user {current_user.github_username}")
            else:
                # User hasn't installed the GitHub App - return empty
                logger.info(f"No GitHub App installation for user {current_user.github_username}")
        except Exception as e:
            # Log but don't fail - return cached data if available
            logger.warning(f"Failed to sync from GitHub: {e}")

    # Return from database
    repositories, total = await repository_service.get_user_repositories(db_user_id, page, per_page)

    # Transform to response format
    response_repos = [_repo_to_response(repo) for repo in repositories]

    return RepositoryListResponse(
        repositories=response_repos,
        total=total,
        page=page,
        per_page=per_page,
        has_more=(page * per_page) < total,
    )


def _repo_to_response(repo: Repository) -> RepositoryResponse:
    """Convert database Repository model to API response."""
    owner, name = repo.github_full_name.split("/", 1)
    return RepositoryResponse(
        id=repo.github_repo_id,
        uuid=str(repo.id),  # Database UUID for API operations like chat
        full_name=repo.github_full_name,
        name=name,
        owner=owner,
        default_branch=repo.default_branch,
        private=False,  # Not stored in DB
        html_url=f"https://github.com/{repo.github_full_name}",
        description=None,  # Not stored in DB
    )


class BranchResponse(BaseModel):
    """Branch information response."""

    name: str
    is_default: bool = False


class BranchListResponse(BaseModel):
    """List of branches."""

    branches: list[BranchResponse]
    default_branch: str


@router.get("/{owner}/{repo}/branches", response_model=BranchListResponse)
async def list_branches(
    owner: str,
    repo: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> BranchListResponse:
    """List branches for a repository.

    Returns all branches sorted with default branch first.
    """
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub username not available. Please re-authenticate.",
        )

    try:
        installation = await github_service.get_installation_for_user(current_user.github_username)

        if not installation:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=GITHUB_NOT_CONFIGURED_MSG,
            )

        installation_id = installation["id"]
        access_token = await github_service.get_installation_access_token(installation_id)

        # Get repository info for default branch
        repo_data = await github_service.get_repository(owner, repo, access_token)
        default_branch = repo_data.get("default_branch", "main")

        # Get all branches
        repo_full_name = f"{owner}/{repo}"
        branches_data = await github_service.list_branches(repo_full_name, access_token)

        # Build response with default branch marked
        branches = [
            BranchResponse(
                name=branch["name"],
                is_default=branch["name"] == default_branch,
            )
            for branch in branches_data
        ]

        # Sort with default branch first
        branches.sort(key=lambda b: (not b.is_default, b.name))

        return BranchListResponse(
            branches=branches,
            default_branch=default_branch,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to list branches for {owner}/{repo}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list branches: {e!s}",
        ) from e


@router.get("/{owner}/{repo}", response_model=RepositoryResponse)
async def get_repository(
    owner: str,
    repo: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> RepositoryResponse:
    """Get details for a specific repository."""
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub username not available. Please re-authenticate.",
        )

    try:
        installation = await github_service.get_installation_for_user(current_user.github_username)

        if not installation:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=GITHUB_NOT_CONFIGURED_MSG,
            )

        installation_id = installation["id"]
        access_token = await github_service.get_installation_access_token(installation_id)

        repo_data = await github_service.get_repository(owner, repo, access_token)

        return RepositoryResponse(
            id=repo_data["id"],
            full_name=repo_data["full_name"],
            name=repo_data["name"],
            owner=repo_data["owner"]["login"],
            default_branch=repo_data.get("default_branch", "main"),
            private=repo_data["private"],
            html_url=repo_data["html_url"],
            description=repo_data.get("description"),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch repository {owner}/{repo}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch repository: {e!s}",
        ) from e


@router.post("/{owner}/{repo}/analyze", response_model=AnalysisResponse)
async def analyze_repository(
    owner: str,
    repo: str,
    branch: str = Query(None, description="Branch to analyze (defaults to default branch)"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    _rate_limit: AnalysisRateLimit = None,
) -> AnalysisResponse:
    """Analyze a repository to detect project type and configuration."""
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub username not available. Please re-authenticate.",
        )

    try:
        # Get installation for user
        installation = await github_service.get_installation_for_user(current_user.github_username)

        if not installation:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=GITHUB_NOT_CONFIGURED_MSG,
            )

        installation_id = installation["id"]
        access_token = await github_service.get_installation_access_token(installation_id)

        # Get repository info to determine default branch if not specified
        repo_full_name = f"{owner}/{repo}"
        if not branch:
            repo_data = await github_service.get_repository(owner, repo, access_token)
            branch = repo_data.get("default_branch", "main")

        # Perform analysis
        result = await analysis_service.analyze_repository(repo_full_name, branch, access_token)

        # Determine recommended tier
        recommended_tier = _get_recommended_tier(result)

        return AnalysisResponse(
            project_type=result.project_type,
            detected_env_vars=result.detected_env_vars,
            package_manager=result.package_manager.value,
            node_version=result.node_version,
            framework_version=result.framework_version,
            build_command=result.build_command,
            output_directory=result.output_directory,
            has_database=result.has_database,
            has_docker=result.has_docker,
            has_typescript=result.has_typescript,
            recommended_tier=recommended_tier,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to analyze repository {owner}/{repo}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to analyze repository: {e!s}",
        ) from e


@router.post("/{owner}/{repo}/scan", response_model=MonorepoAnalysisResponse)
async def deep_scan_repository(
    owner: str,
    repo: str,
    branch: str = Query(None, description="Branch to scan (defaults to default branch)"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    _rate_limit: AnalysisRateLimit = None,
) -> MonorepoAnalysisResponse:
    """Perform deep scan to detect all services in repository.

    This endpoint performs a comprehensive scan of the repository to detect:
    - All deployable services (frontend, backend, workers, etc.)
    - Monorepo workspace configuration (npm, pnpm, turborepo, nx, lerna)
    - Environment variables from .env.example files
    - Dockerfile-based services with port detection

    Returns a complete analysis suitable for multi-service deployment.
    """
    if not current_user.github_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub username not available. Please re-authenticate.",
        )

    try:
        # Get installation for user
        installation = await github_service.get_installation_for_user(current_user.github_username)

        if not installation:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=GITHUB_NOT_CONFIGURED_MSG,
            )

        installation_id = installation["id"]
        access_token = await github_service.get_installation_access_token(installation_id)

        # Get repository info to determine default branch if not specified
        repo_full_name = f"{owner}/{repo}"
        if not branch:
            repo_data = await github_service.get_repository(owner, repo, access_token)
            branch = repo_data.get("default_branch", "main")

        # Perform deep scan to detect all services
        analysis = await analysis_service.detect_all_services(repo_full_name, branch, access_token)

        # Convert to response model
        return MonorepoAnalysisResponse(
            is_monorepo=analysis.is_monorepo,
            workspace_type=analysis.workspace_type,
            services=[DetectedServiceResponse.from_detected(s) for s in analysis.services],
            shared_env_vars=[
                DetectedEnvVarResponse(
                    key=ev.key,
                    classification=ev.classification,
                    default_value=ev.default_value,
                    source_file=ev.source_file,
                    source_line=ev.source_line,
                    is_required=ev.is_required,
                )
                for ev in analysis.shared_env_vars
            ],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to scan repository {owner}/{repo}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to scan repository: {e!s}",
        ) from e


@router.post("/{owner}/{repo}/analyze/async", response_model=AsyncAnalysisResponse)
async def analyze_repository_async(
    owner: str,
    repo: str,
    branch: str = Query(None, description="Branch to analyze (defaults to default branch)"),
    _current_user: AuthenticatedUser = Depends(get_current_user),
) -> AsyncAnalysisResponse:
    """Start async repository analysis."""
    # Parameters are validated but not used in this stub implementation
    _ = (owner, repo, branch)
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=GITHUB_NOT_CONFIGURED_MSG,
    )


@router.get("/{owner}/{repo}/files")
async def list_repository_files(
    owner: str,
    repo: str,
    branch: str = Query(None, description="Branch (defaults to default branch)"),
    _current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """List files in a repository."""
    # Parameters are validated but not used in this stub implementation
    _ = (owner, repo, branch)
    # TODO: Implement GitHub token storage to enable this endpoint
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="GitHub integration not yet configured. Please set up GitHub App.",
    )


def _get_recommended_tier(result: AnalysisResult) -> str:
    """Determine recommended pricing tier based on analysis.

    Args:
        result: Analysis result

    Returns:
        Recommended tier name
    """
    # Complex projects with database need higher tier
    if result.has_database:
        return "professional"

    # Projects with many dependencies might need more resources
    total_deps = len(result.dependencies) + len(result.dev_dependencies)
    if total_deps > 50:
        return "professional"
    elif total_deps > 20:
        return "starter"

    # Static sites and simple apps can use free tier
    if result.project_type in [ProjectType.STATIC, ProjectType.REACT, ProjectType.VUE]:
        return "free"

    # Server-rendered frameworks need at least starter
    return "starter"
