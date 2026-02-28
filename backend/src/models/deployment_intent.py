"""
DeploymentIntent Pydantic schema.
Core schema for AI-generated deployment configuration.

DEPRECATED: This module is deprecated as of the Context Lake architecture migration.

The DeploymentIntent model has been replaced by direct Terraform generation
via the Context Lake architecture. See:
- backend/src/services/context_lake/ for the new context aggregation
- backend/src/services/agents/terraform_agent.py for Terraform generation
- backend/src/models/terraform_output.py for the new output model

This file is kept temporarily for backward compatibility and will be removed
in a future major version.
"""

import warnings
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr

from src.models.cloud_provider import (  # noqa: F401 - re-exported for backward compat
    DEFAULT_REGIONS,
    CloudProvider,
    get_default_region,
)
from src.models.project_type import ProjectType

# Issue deprecation warning when module is imported
warnings.warn(
    "deployment_intent module is deprecated. Use context_lake and terraform_agent instead.",
    DeprecationWarning,
    stacklevel=2,
)


class DeploymentMode(str, Enum):
    """How a service will be deployed."""

    BUILDPACK = "buildpack"  # Auto-detect from package.json, requirements.txt, etc.
    DOCKERFILE = "dockerfile"  # Use explicit Dockerfile
    DOCKER_COMPOSE = "compose"  # Parse docker-compose.yml for services


class EnvVarClassification(str, Enum):
    """Classification of environment variables for smart prompting."""

    SECRET = "secret"  # API keys, passwords, tokens, credentials - masked input
    CONFIG = "config"  # URLs, ports, feature flags - plain input
    OPTIONAL = "optional"  # Has default in code, can be skipped


class DeploymentTarget(str, Enum):
    """Target deployment type within a cloud provider.

    For DigitalOcean:
    - APP_PLATFORM: Fully managed PaaS (auto-deploy, managed SSL)
    - DROPLET: VM-based deployment with Docker (more control, lower cost)
    """

    APP_PLATFORM = "app_platform"  # DO App Platform, Cloudflare Pages, etc.
    DROPLET = "droplet"  # DO Droplet with Docker
    KUBERNETES = "kubernetes"  # DO Kubernetes (future)


class ResourceType(str, Enum):
    """Cloud resource types."""

    # Existing high-level types
    APP_PLATFORM = "app_platform"
    PAGES = "pages"
    WORKERS = "workers"
    DATABASE = "database"
    STORAGE = "storage"
    WEB_SERVICE = "web_service"

    # Compute
    DROPLET = "droplet"
    KUBERNETES_CLUSTER = "kubernetes_cluster"

    # Networking
    LOAD_BALANCER = "load_balancer"
    VPC = "vpc"
    FIREWALL = "firewall"
    RESERVED_IP = "reserved_ip"
    DOMAIN = "domain"
    DNS_RECORD = "dns_record"

    # Storage - specific DO resources
    SPACES_BUCKET = "spaces_bucket"
    BLOCK_VOLUME = "block_volume"

    # Registry
    CONTAINER_REGISTRY = "container_registry"

    # Monitoring
    UPTIME_CHECK = "uptime_check"
    MONITOR_ALERT = "monitor_alert"


class ScalingTier(str, Enum):
    """Predefined scaling tiers with resource allocations."""

    FREE = "free"  # Free tier - $0/mo
    STARTER = "starter"  # 512MB RAM, 1 vCPU, 1 replica - $5/mo
    BASIC = "basic"  # 512MB RAM, 1 vCPU, 1 replica - $5/mo
    PROFESSIONAL = "professional"  # 1GB RAM, 1 vCPU, 2 replicas - $12/mo
    PRODUCTION = "production"  # 2GB RAM, 2 vCPU, 3 replicas - $25/mo
    ENTERPRISE = "enterprise"  # Custom - $100+/mo


# Tier specifications for reference
TIER_SPECS = {
    ScalingTier.FREE: {"memory_mb": 256, "cpu_count": 1, "replicas": 1, "estimated_cost": 0.0},
    ScalingTier.STARTER: {"memory_mb": 512, "cpu_count": 1, "replicas": 1, "estimated_cost": 5.0},
    ScalingTier.BASIC: {"memory_mb": 512, "cpu_count": 1, "replicas": 1, "estimated_cost": 5.0},
    ScalingTier.PROFESSIONAL: {"memory_mb": 1024, "cpu_count": 1, "replicas": 2, "estimated_cost": 12.0},
    ScalingTier.PRODUCTION: {"memory_mb": 2048, "cpu_count": 2, "replicas": 3, "estimated_cost": 25.0},
    ScalingTier.ENTERPRISE: {"memory_mb": 4096, "cpu_count": 4, "replicas": 5, "estimated_cost": 100.0},
}


class ScalingConfig(BaseModel):
    """Scaling configuration for deployments."""

    min_instances: int = Field(default=1, ge=1, description="Minimum number of instances")
    max_instances: int = Field(default=3, ge=1, description="Maximum number of instances")
    auto_scale: bool = Field(default=False, description="Enable auto-scaling")


class EnvironmentVariable(BaseModel):
    """Environment variable specification."""

    name: str = Field(..., min_length=1, max_length=256, description="Variable name")
    value: str | None = Field(default=None, description="Variable value (None if not set)")
    is_secret: bool = Field(default=False, description="Whether value is sensitive")
    required: bool = Field(default=True, description="Whether variable is required")


class ResourceSpec(BaseModel):
    """Simple resource specification for cognitive service output."""

    cpu: str = Field(default="1 vCPU", description="CPU allocation (e.g., '1 vCPU')")
    memory: str = Field(default="512 MB", description="Memory allocation (e.g., '512 MB')")
    storage: str = Field(default="10 GB", description="Storage allocation (e.g., '10 GB')")


class DetailedResourceSpec(BaseModel):
    """Detailed cloud resource specification for provisioning."""

    type: ResourceType = Field(..., description="Resource type")
    name: str = Field(..., min_length=1, max_length=64, description="Resource name")
    tier: ScalingTier = Field(default=ScalingTier.BASIC, description="Scaling tier")
    region: str = Field(default="nyc1", description="Deployment region")
    replicas: int = Field(default=1, ge=1, le=10, description="Number of replicas")
    memory_mb: int = Field(default=512, ge=128, le=8192, description="Memory in MB")
    cpu_count: int = Field(default=1, ge=1, le=8, description="CPU count")


class DeploymentIntent(BaseModel):
    """
    Core schema for AI-generated deployment configuration.
    This is the ONLY output from the Cognitive Plane.
    """

    # Version and identification
    version: str = Field(default="1.0.0", description="Schema version")
    repository_id: str | None = Field(default=None, description="Repository identifier")

    # Project and provider
    project_type: ProjectType = Field(..., description="Detected project type")
    cloud_provider: CloudProvider = Field(..., alias="provider", description="Target cloud provider")
    deployment_target: DeploymentTarget = Field(
        default=DeploymentTarget.APP_PLATFORM,
        description="Target deployment type (app_platform=PaaS, droplet=VM with Docker)",
    )
    region: str = Field(default="nyc1", description="Deployment region")

    # Scaling configuration
    scaling_tier: ScalingTier = Field(default=ScalingTier.STARTER, description="Scaling tier")
    resources: ResourceSpec = Field(default_factory=ResourceSpec, description="Resource specification")
    scaling: ScalingConfig | None = Field(default=None, description="Scaling configuration")

    # Environment and build settings
    environment_variables: list[str] = Field(default_factory=list, description="Required environment variable names")
    build_command: str | None = Field(default=None, description="Build command")
    start_command: str | None = Field(default=None, description="Start command")
    output_directory: str | None = Field(default=None, description="Build output directory")
    dockerfile_path: str | None = Field(default=None, description="Path to Dockerfile if Docker project")

    # Optional metadata
    expected_url_pattern: str | None = Field(default=None, description="Expected URL pattern for the deployment")
    estimated_monthly_cost_usd: float = Field(default=0.0, ge=0, description="Estimated monthly cost in USD")
    ascii_diagram: str | None = Field(default=None, description="Pre-rendered ASCII architecture diagram")

    # Neo-inspired transparency fields
    assumptions: list[str] = Field(
        default_factory=list,
        description="Assumptions made during analysis (e.g., 'Using smallest droplet size', 'Default region: nyc3')",
    )
    risks: list[str] = Field(
        default_factory=list, description="Risks and requirements (e.g., 'No SSL configured', 'Requires API token')"
    )

    @property
    def provider(self) -> CloudProvider:
        """Backward compatible alias for cloud_provider."""
        return self.cloud_provider

    model_config = {
        "populate_by_name": True,
        "json_schema_extra": {
            "example": {
                "version": "1.0.0",
                "repository_id": "my-nextjs-app",
                "project_type": "nextjs",
                "cloud_provider": "digitalocean",
                "deployment_target": "app_platform",
                "region": "nyc1",
                "scaling_tier": "starter",
                "resources": {
                    "cpu": "1 vCPU",
                    "memory": "512 MB",
                    "storage": "10 GB",
                },
                "scaling": {
                    "min_instances": 1,
                    "max_instances": 3,
                    "auto_scale": False,
                },
                "environment_variables": ["NODE_ENV", "DATABASE_URL"],
                "build_command": "npm run build",
                "start_command": "npm start",
                "output_directory": ".next",
                "expected_url_pattern": "*.ondigitalocean.app",
                "estimated_monthly_cost_usd": 5.0,
                "ascii_diagram": "┌─────────────────┐\n│   Next.js App   │\n└─────────────────┘",
            }
        },
    }


class DeploymentIntentRequest(BaseModel):
    """Request for generating a deployment intent."""

    repository_id: UUID = Field(..., description="Repository to analyze")
    provider: CloudProvider = Field(..., description="Target cloud provider")
    environment_variables: dict[str, str] | None = Field(
        default=None, description="Pre-filled environment variable values"
    )


class DeploymentIntentResponse(BaseModel):
    """Response containing generated deployment intent."""

    intent_id: UUID = Field(..., description="Unique intent identifier")
    deployment_intent: DeploymentIntent = Field(..., description="Generated deployment configuration")
    expires_at: str = Field(..., description="ISO timestamp when intent expires")


# =============================================================================
# Multi-Service Monorepo Support Models
# =============================================================================


class DetectedEnvVar(BaseModel):
    """Environment variable with classification metadata for smart prompting."""

    key: str = Field(..., min_length=1, description="Environment variable name")
    classification: EnvVarClassification = Field(
        default=EnvVarClassification.CONFIG, description="Classification for UI rendering (secret=masked, config=plain)"
    )
    default_value: str | None = Field(default=None, description="Default value if any")
    source_file: str | None = Field(default=None, description="File where the env var was found")
    source_line: int | None = Field(default=None, description="Line number where found")
    is_required: bool = Field(default=True, description="Whether the variable is required")


class ServiceEnvVarReference(BaseModel):
    """Reference to another service's output (Render-inspired fromService pattern)."""

    from_service: str = Field(..., description="Name of the service to reference")
    property: str = Field(default="url", description="Property to reference: 'host', 'port', 'url', or an env var key")


class EnvVarValue(BaseModel):
    """Environment variable value - can be literal, reference, or auto-generated."""

    key: str = Field(..., description="Environment variable name")
    value: str | None = Field(default=None, description="Literal value if provided")
    from_service: ServiceEnvVarReference | None = Field(
        default=None, description="Cross-service reference (e.g., BACKEND_URL = backend.url)"
    )
    generate: bool = Field(default=False, description="Auto-generate secret (base64-encoded 256-bit value)")


class DetectedService(BaseModel):
    """A deployable service detected in a repository."""

    name: str = Field(..., min_length=1, description="Service name (e.g., 'frontend', 'api')")
    source_dir: str = Field(
        default=".", description="Source directory relative to repo root (e.g., '.', 'frontend', 'apps/web')"
    )
    project_type: ProjectType = Field(..., description="Detected project type")
    framework: str | None = Field(
        default=None, description="Detected framework with version (e.g., 'Next.js 14', 'FastAPI')"
    )

    # Build configuration
    build_command: str | None = Field(default=None, description="Build command")
    start_command: str | None = Field(default=None, description="Start/run command")
    output_directory: str | None = Field(default=None, description="Build output directory")

    # Deployment mode
    deployment_mode: DeploymentMode = Field(
        default=DeploymentMode.BUILDPACK, description="How this service should be deployed"
    )
    dockerfile_path: str | None = Field(
        default=None, description="Path to Dockerfile relative to source_dir (if deployment_mode=dockerfile)"
    )
    docker_context: str | None = Field(default=None, description="Docker build context directory")
    exposed_port: int | None = Field(
        default=None, description="Port the service exposes (from Dockerfile EXPOSE or detection)"
    )

    # Environment variables
    detected_env_vars: list[DetectedEnvVar] = Field(
        default_factory=list, description="Environment variables detected in this service"
    )

    # Deployment hints
    suggested_provider: CloudProvider | None = Field(
        default=None, description="Suggested cloud provider for this service type"
    )
    is_static: bool = Field(default=False, description="Whether this is a static site (no server runtime)")


class SharedEnvVarGroup(BaseModel):
    """Shared environment variables across multiple services (Render-inspired pattern)."""

    name: str = Field(..., description="Group name (e.g., 'database-config', 'logging')")
    env_vars: list[DetectedEnvVar] = Field(default_factory=list, description="Environment variables in this group")


class MonorepoAnalysis(BaseModel):
    """Result of scanning a repository for deployable services."""

    is_monorepo: bool = Field(default=False, description="Whether the repo contains multiple services")
    workspace_type: str | None = Field(
        default=None, description="Workspace tooling: 'npm-workspaces', 'pnpm', 'turborepo', 'nx', 'lerna', or None"
    )
    services: list[DetectedService] = Field(default_factory=list, description="All deployable services detected")
    shared_env_vars: list[DetectedEnvVar] = Field(
        default_factory=list, description="Shared environment variables from root .env.example"
    )


class ExternalDependencyType(str, Enum):
    """Types of external dependencies that can be brought in."""

    DATABASE = "database"  # PostgreSQL, MySQL, MongoDB, etc.
    CACHE = "cache"  # Redis, Memcached
    MESSAGE_QUEUE = "message_queue"  # RabbitMQ, Kafka
    STORAGE = "storage"  # S3-compatible storage
    API = "api"  # External API endpoint
    OTHER = "other"


class ExternalDependency(BaseModel):
    """External dependency for "Bring Your Own" resources.

    Allows users to use existing databases, caches, or other services
    instead of provisioning new ones.

    Example:
        ExternalDependency(
            name="PostgreSQL",
            dependency_type=ExternalDependencyType.DATABASE,
            env_var_name="DATABASE_URL",
            connection_string=SecretStr("postgresql://myuser:secretpassword@db.example.com:5432/myapp"),
        )
    """

    name: str = Field(..., description="Human-readable name (e.g., 'PostgreSQL', 'Redis')")
    dependency_type: ExternalDependencyType = Field(
        default=ExternalDependencyType.DATABASE,
        description="Type of external dependency",
    )
    env_var_name: str = Field(..., description="Environment variable name to inject (e.g., 'DATABASE_URL')")
    connection_string: SecretStr = Field(..., description="Connection string (encrypted in storage)")
    services: list[str] = Field(
        default_factory=list,
        description="Service names that use this dependency (empty = all services)",
    )
    verify_connection: bool = Field(
        default=True,
        description="Whether to verify connectivity before deployment",
    )


class MultiServiceIntent(BaseModel):
    """Deployment intent for multi-service repositories."""

    version: str = Field(default="2.0.0", description="Schema version")
    repository_url: str = Field(..., description="Full repository URL or owner/repo")
    branch: str = Field(default="main", description="Branch to deploy")
    cloud_provider: CloudProvider = Field(..., description="Target cloud provider")
    region: str = Field(default="nyc1", description="Deployment region")

    # Services to deploy
    services: list[DetectedService] = Field(default_factory=list, description="Services to deploy")

    # Per-service scaling configuration
    scaling_configs: dict[str, ScalingConfig] = Field(
        default_factory=dict, description="Scaling config per service (service_name -> config)"
    )

    # Shared configuration
    shared_env_groups: list[SharedEnvVarGroup] = Field(
        default_factory=list, description="Shared environment variable groups"
    )

    # External dependencies ("Bring Your Own DB")
    external_dependencies: list[ExternalDependency] = Field(
        default_factory=list,
        description="External dependencies to use instead of provisioning new ones",
    )

    # Cost estimation
    estimated_total_cost_usd: float = Field(
        default=0.0, ge=0, description="Estimated total monthly cost for all services"
    )
