"""
Application settings using Pydantic BaseSettings.
Loads configuration from environment variables with validation.
"""

from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, PostgresDsn, RedisDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    environment: Literal["development", "staging", "production"] = Field(
        default="development",
        description="Application environment",
    )
    debug: bool = Field(default=False, description="Enable debug mode")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Logging level",
    )
    api_host: str = Field(default="0.0.0.0", description="API host")
    api_port: int = Field(default=8000, description="API port")

    # Database
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://fullrestore:fullrestore_dev@localhost:5432/fullrestore",
        description="PostgreSQL connection URL",
    )

    # Redis
    redis_url: RedisDsn = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL",
    )

    # AWS S3 / MinIO
    s3_endpoint_url: str | None = Field(
        default=None,
        description="S3 endpoint URL (for MinIO/localstack)",
    )
    s3_access_key: str = Field(
        default="minioadmin",
        description="S3 access key",
    )
    s3_secret_key: str = Field(
        default="minioadmin",
        description="S3 secret key",
    )
    s3_region: str = Field(default="us-east-1", description="S3 region")
    s3_bucket_tfstate: str = Field(
        default="fullrestore-tfstate",
        description="S3 bucket for Terraform state files",
    )
    s3_bucket_sboms: str = Field(
        default="fullrestore-sboms",
        description="S3 bucket for SBOM storage",
    )
    s3_bucket_exports: str = Field(
        default="fullrestore-exports",
        description="S3 bucket for infrastructure exports",
    )

    # Authentication
    jwt_secret_key: str = Field(
        default="dev-secret-key-change-in-production",
        description="JWT signing key",
    )
    jwt_algorithm: str = Field(default="HS256", description="JWT algorithm")
    jwt_access_token_expire_minutes: int = Field(
        default=60,  # 1 hour for development (15 min in production via env var)
        description="Access token expiration in minutes (1h dev, 15min prod recommended)",
    )
    jwt_refresh_token_expire_days: int = Field(
        default=7,
        description="Refresh token expiration in days",
    )

    # GitHub OAuth
    github_client_id: str = Field(
        default="",
        description="GitHub OAuth client ID",
    )
    github_client_secret: str = Field(
        default="",
        description="GitHub OAuth client secret",
    )
    github_app_id: str = Field(
        default="",
        description="GitHub App ID",
    )
    github_app_slug: str = Field(
        default="fullrestore-dev",
        description="GitHub App URL slug (the name in github.com/apps/<slug>)",
    )
    github_app_private_key: str = Field(
        default="",
        description="GitHub App private key (PEM format)",
    )
    github_webhook_secret: str = Field(
        default="",
        description="GitHub webhook secret for signature verification",
    )

    # LLM Provider Configuration
    # Supports: anthropic (direct), bedrock (AWS), vertexai (GCP), ollama (local)
    llm_provider: Literal["anthropic", "bedrock", "vertexai", "ollama"] = Field(
        default="anthropic",
        description="LLM provider to use for agent orchestration",
    )

    # Anthropic (Direct API)
    anthropic_api_key: str = Field(
        default="",
        description="Anthropic API key for Claude (used when llm_provider=anthropic)",
    )
    anthropic_model: str = Field(
        default="claude-sonnet-4-5-20250929",
        description="Claude model to use",
    )

    # AWS Bedrock (for using Claude via AWS)
    bedrock_region: str = Field(
        default="us-east-1",
        description="AWS region for Bedrock (used when llm_provider=bedrock)",
    )
    bedrock_model_id: str = Field(
        default="anthropic.claude-sonnet-4-5-20250929-v1:0",
        description="Bedrock model ID",
    )

    # Google Vertex AI (for using Claude via GCP)
    vertexai_project: str = Field(
        default="",
        description="GCP project ID (used when llm_provider=vertexai)",
    )
    vertexai_location: str = Field(
        default="us-central1",
        description="Vertex AI location/region",
    )
    vertexai_model: str = Field(
        default="claude-sonnet-4-5-20250929@20250929",
        description="Vertex AI model name",
    )

    # Ollama (Local LLMs via LiteLLM bridge)
    ollama_host: str = Field(
        default="http://localhost:11434",
        description="Ollama server URL (used when llm_provider=ollama)",
    )
    ollama_model: str = Field(
        default="llama3.1",
        description="Ollama model name",
    )

    # BAML Feature Flag (for structured extraction)
    feature_flag_baml_cognitive: bool = Field(
        default=True,
        description="Use BAML for cognitive service (structured extraction with 80% token savings)",
    )

    # Claude Agent SDK Feature Flags
    # See: thoughts/shared/plans/2026-01-26-claude-agent-sdk-migration.md
    use_sdk_for_deployments: bool = Field(
        default=False,
        description="Use Claude Agent SDK for deployment agent (APPLY mode only, experimental)",
    )
    sdk_subprocess_timeout: int = Field(
        default=600,
        description="Timeout for SDK subprocess execution in seconds",
    )

    # Codex App Server rollout controls
    codex_appserver_enabled: bool = Field(
        default=False,
        description="Enable Codex App Server JSON-RPC endpoint",
    )
    codex_appserver_canary_user_ids: str = Field(
        default="",
        description="Comma-separated UUID allowlist for Codex App Server canary rollout",
    )

    # Provider Credential Encryption
    credential_encryption_key: str = Field(
        default="dev-encryption-key-32-bytes-!!!",
        description="32-byte encryption key for provider credentials (AES-256)",
    )

    # Rate Limiting
    rate_limit_general: int = Field(
        default=100,
        description="General API rate limit per minute",
    )
    rate_limit_deployments: int = Field(
        default=10,
        description="Deployment trigger rate limit per minute",
    )
    rate_limit_analysis: int = Field(
        default=5,
        description="Analysis trigger rate limit per minute",
    )

    # Request Size Limits
    max_request_body_size: int = Field(
        default=10 * 1024 * 1024,  # 10 MB
        description="Maximum request body size in bytes",
    )

    # Sandbox
    sandbox_runtime: Literal["docker", "firecracker"] = Field(
        default="docker",
        description="Sandbox runtime to use",
    )
    sandbox_timeout_seconds: int = Field(
        default=600,
        description="Maximum sandbox execution time in seconds",
    )
    sandbox_memory_limit_mb: int = Field(
        default=512,
        description="Sandbox memory limit in MB",
    )

    # Frontend URL (for redirects)
    frontend_url: str = Field(
        default="http://localhost:3000",
        description="Frontend URL for OAuth redirects",
    )

    # GitOps / Atlantis
    gitops_enabled: bool = Field(
        default=False,
        description="Enable GitOps workflow (PR-based Terraform)",
    )
    gitops_default_branch: str = Field(
        default="main",
        description="Default branch for GitOps PRs",
    )
    atlantis_url: str = Field(
        default="http://localhost:4141",
        description="Atlantis server URL",
    )
    atlantis_gh_user: str = Field(
        default="",
        description="GitHub user for Atlantis",
    )

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret(cls, v: str, info: Any) -> str:
        """Ensure JWT secret is not default in production and meets minimum length."""
        # Check minimum length
        if len(v) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters")

        # Check for default value in production
        env = info.data.get("environment", "development")
        if env == "production" and v == "dev-secret-key-change-in-production":
            raise ValueError("JWT_SECRET_KEY must be changed in production")

        return v

    @field_validator("credential_encryption_key")
    @classmethod
    def validate_encryption_key(cls, v: str, info: Any) -> str:
        """Ensure encryption key is exactly 32 bytes for AES-256 and not default in production."""
        if len(v) != 32:
            raise ValueError("credential_encryption_key must be exactly 32 characters")

        # Check for default value in production
        env = info.data.get("environment", "development")
        if env == "production" and v == "dev-encryption-key-32-bytes-!!!":
            raise ValueError("CREDENTIAL_ENCRYPTION_KEY must be changed in production")

        return v

    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.environment == "development"

    @property
    def codex_appserver_canary_set(self) -> set[str]:
        """Parse CODEX_APPSERVER_CANARY_USER_IDS into a normalized UUID string set."""
        raw_values = [value.strip() for value in self.codex_appserver_canary_user_ids.split(",")]
        return {value for value in raw_values if value}


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
