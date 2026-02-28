"""
Pydantic models for FullRestore.
"""

from src.models.chat import (
    AgentMode,
    ChatMessage,
    ChatMessageBase,
    ChatMessageCreate,
    ChatSession,
    ChatSessionBase,
    ChatSessionCreate,
    ChatSessionList,
    ChatSessionUpdate,
    ChatSessionWithMessages,
    FileContext,
    GenerateTitleResponse,
    MessageRole,
    SendMessageRequest,
    SendMessageResponse,
)
from src.models.cloud_provider import CloudProvider
from src.models.deployment import (
    BatchDeploymentRequest,
    BatchDeploymentResponse,
    Deployment,
    DeploymentBase,
    DeploymentCreate,
    DeploymentHistory,
    DeploymentList,
    DeploymentStatus,
    DeploymentSummary,
    DeploymentUpdate,
    PlanStatus,
    PullRequestStatus,
)
from src.models.deployment_intent import (
    TIER_SPECS,
    DeploymentIntent,
    DeploymentIntentRequest,
    DeploymentIntentResponse,
    EnvironmentVariable,
    ResourceSpec,
    ResourceType,
    ScalingTier,
)
from src.models.deployment_log import (
    DeploymentLogCreate,
    DeploymentLogEntry,
    DeploymentLogsQuery,
    DeploymentLogsResponse,
    LogType,
)
from src.models.infrastructure_state import (
    DriftReport,
    InfrastructureDashboard,
    InfrastructureExportRequest,
    InfrastructureExportResponse,
    InfrastructureState,
    ProviderSummary,
    ResourceState,
)
from src.models.notification import (
    Notification,
    NotificationBase,
    NotificationCreate,
    NotificationList,
    NotificationMarkAllRead,
    NotificationMarkRead,
    NotificationType,
)
from src.models.project_type import ProjectType
from src.models.provider import (
    ProviderCredential,
    ProviderCredentialCreate,
    ProviderCredentialList,
    ProviderCredentialUpdate,
    ProviderHealth,
    ProviderType,
    ProviderValidationResult,
)
from src.models.repository import (
    DetectedEnvVar,
    Repository,
    RepositoryBase,
    RepositoryCreate,
    RepositoryList,
    RepositoryUpdate,
)
from src.models.repository_group import (
    RepositoryGroup,
    RepositoryGroupBase,
    RepositoryGroupCreate,
    RepositoryGroupList,
    RepositoryGroupUpdate,
    RepositoryGroupWithMembers,
)
from src.models.sbom_record import (
    PackageInfo,
    SBOMDownloadResponse,
    SBOMRecord,
    SBOMRecordCreate,
    VulnerabilitySummary,
)
from src.models.user import (
    User,
    UserBase,
    UserCreate,
    UserPublic,
    UserQuota,
    UserUpdate,
)

__all__ = [
    "TIER_SPECS",
    # Chat
    "AgentMode",
    # Deployment
    "BatchDeploymentRequest",
    "BatchDeploymentResponse",
    "ChatMessage",
    "ChatMessageBase",
    "ChatMessageCreate",
    "ChatSession",
    "ChatSessionBase",
    "ChatSessionCreate",
    "ChatSessionList",
    "ChatSessionUpdate",
    "ChatSessionWithMessages",
    # Deployment Intent
    "CloudProvider",
    "Deployment",
    "DeploymentBase",
    "DeploymentCreate",
    "DeploymentHistory",
    "DeploymentIntent",
    "DeploymentIntentRequest",
    "DeploymentIntentResponse",
    "DeploymentList",
    # Deployment Log
    "DeploymentLogCreate",
    "DeploymentLogEntry",
    "DeploymentLogsQuery",
    "DeploymentLogsResponse",
    "DeploymentStatus",
    "DeploymentSummary",
    "DeploymentUpdate",
    # Repository
    "DetectedEnvVar",
    # Infrastructure State
    "DriftReport",
    "EnvironmentVariable",
    "FileContext",
    "GenerateTitleResponse",
    "InfrastructureDashboard",
    "InfrastructureExportRequest",
    "InfrastructureExportResponse",
    "InfrastructureState",
    "LogType",
    "MessageRole",
    # Notification
    "Notification",
    "NotificationBase",
    "NotificationCreate",
    "NotificationList",
    "NotificationMarkAllRead",
    "NotificationMarkRead",
    "NotificationType",
    # SBOM
    "PackageInfo",
    "PlanStatus",
    "ProjectType",
    # Provider
    "ProviderCredential",
    "ProviderCredentialCreate",
    "ProviderCredentialList",
    "ProviderCredentialUpdate",
    "ProviderHealth",
    "ProviderSummary",
    "ProviderType",
    "ProviderValidationResult",
    "PullRequestStatus",
    "Repository",
    "RepositoryBase",
    "RepositoryCreate",
    # Repository Group
    "RepositoryGroup",
    "RepositoryGroupBase",
    "RepositoryGroupCreate",
    "RepositoryGroupList",
    "RepositoryGroupUpdate",
    "RepositoryGroupWithMembers",
    "RepositoryList",
    "RepositoryUpdate",
    "ResourceSpec",
    "ResourceState",
    "ResourceType",
    "SBOMDownloadResponse",
    "SBOMRecord",
    "SBOMRecordCreate",
    "ScalingTier",
    "SendMessageRequest",
    "SendMessageResponse",
    # User
    "User",
    "UserBase",
    "UserCreate",
    "UserPublic",
    "UserQuota",
    "UserUpdate",
    "VulnerabilitySummary",
]
