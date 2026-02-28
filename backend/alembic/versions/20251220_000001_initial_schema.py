"""Initial database schema with all core tables.

Revision ID: 20251220_000001
Revises:
Create Date: 2025-12-20

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20251220_000001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create extension for UUID generation
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')

    # Users table (synced from Supabase Auth)
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("github_id", sa.BigInteger, unique=True, nullable=False),
        sa.Column("github_username", sa.Text, nullable=False),
        sa.Column("email", sa.Text, nullable=True),
        sa.Column("avatar_url", sa.Text, nullable=True),
        # Resource quota limits (FR-052)
        sa.Column("quota_max_deployments", sa.Integer, server_default="10", nullable=False),
        sa.Column("quota_max_repositories", sa.Integer, server_default="50", nullable=False),
        sa.Column("quota_max_concurrent_deployments", sa.Integer, server_default="3", nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )
    op.create_index("ix_users_github_id", "users", ["github_id"])
    op.create_index("ix_users_email", "users", ["email"])

    # Cloud provider credentials (encrypted)
    op.create_table(
        "provider_credentials",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.Text, nullable=False),  # 'digitalocean', 'cloudflare'
        sa.Column("encrypted_token", sa.LargeBinary, nullable=False),  # AES-256-GCM encrypted
        sa.Column("token_hint", sa.Text, nullable=True),  # Last 4 chars for display
        sa.Column("is_valid", sa.Boolean, server_default="true", nullable=False),
        sa.Column("validated_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("user_id", "provider", name="uq_provider_credentials_user_provider"),
    )
    op.create_index("ix_provider_credentials_user_id", "provider_credentials", ["user_id"])

    # Connected repositories
    op.create_table(
        "repositories",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("github_repo_id", sa.BigInteger, nullable=False),
        sa.Column("github_full_name", sa.Text, nullable=False),  # 'owner/repo'
        sa.Column("default_branch", sa.Text, server_default="main", nullable=False),
        sa.Column("project_type", sa.Text, nullable=True),  # Detected project type
        sa.Column("detected_env_vars", postgresql.JSONB, nullable=True),  # [{name, required, is_secret}]
        sa.Column("last_analyzed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.UniqueConstraint("user_id", "github_repo_id", name="uq_repositories_user_github_repo"),
    )
    op.create_index("ix_repositories_user_id", "repositories", ["user_id"])
    op.create_index("ix_repositories_github_full_name", "repositories", ["github_full_name"])

    # Repository groups
    op.create_table(
        "repository_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )
    op.create_index("ix_repository_groups_user_id", "repository_groups", ["user_id"])

    # Repository group members
    op.create_table(
        "repository_group_members",
        sa.Column("group_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("repository_groups.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("repository_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("repositories.id", ondelete="CASCADE"), primary_key=True),
    )

    # Deployments
    op.create_table(
        "deployments",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("repository_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.Text, nullable=False),
        sa.Column("status", sa.Text, server_default="pending", nullable=False),
        sa.Column("deployment_intent", postgresql.JSONB, nullable=False),  # Full DeploymentIntent schema
        sa.Column("terraform_state_key", sa.Text, nullable=True),  # S3 key for state file
        sa.Column("live_url", sa.Text, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("version", sa.Integer, server_default="1", nullable=False),
        sa.Column("commit_sha", sa.Text, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("deployed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("destroyed_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index("ix_deployments_user_id", "deployments", ["user_id"])
    op.create_index("ix_deployments_repository_id", "deployments", ["repository_id"])
    op.create_index("ix_deployments_status", "deployments", ["status"])

    # Deployment history (for rollback)
    op.create_table(
        "deployment_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("deployment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deployments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("deployment_intent", postgresql.JSONB, nullable=False),
        sa.Column("terraform_state_key", sa.Text, nullable=True),
        sa.Column("commit_sha", sa.Text, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        # Auto-purge after 30 days
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW() + INTERVAL '30 days'"), nullable=False),
    )
    op.create_index("ix_deployment_history_deployment_id", "deployment_history", ["deployment_id"])
    op.create_index("ix_deployment_history_expires_at", "deployment_history", ["expires_at"])

    # In-app notifications
    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.Text, nullable=False),  # 'deployment_success', 'deployment_failed', 'drift_detected'
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("deployment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deployments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("read", sa.Boolean, server_default="false", nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_read", "notifications", ["read"])

    # Deployment logs (FR-046)
    op.create_table(
        "deployment_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("deployment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deployments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("log_type", sa.Text, nullable=False),  # 'stdout', 'stderr', 'system'
        sa.Column("line", sa.Text, nullable=False),
        sa.Column("timestamp", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )
    op.create_index("ix_deployment_logs_deployment_id", "deployment_logs", ["deployment_id"])
    op.create_index("ix_deployment_logs_timestamp", "deployment_logs", ["timestamp"])

    # SBOM records (security pipeline output)
    op.create_table(
        "sbom_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("deployment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deployments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sbom_s3_key", sa.Text, nullable=False),  # S3 key for full SBOM JSON
        sa.Column("package_count", sa.Integer, nullable=True),
        sa.Column("vulnerability_summary", postgresql.JSONB, nullable=True),  # {critical: 0, high: 0, medium: 0, low: 0}
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )
    op.create_index("ix_sbom_records_deployment_id", "sbom_records", ["deployment_id"])

    # Infrastructure state cache
    op.create_table(
        "infrastructure_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("deployment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("deployments.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("provider", sa.Text, nullable=False),
        sa.Column("resources", postgresql.JSONB, nullable=False),  # Parsed resource state
        sa.Column("is_healthy", sa.Boolean, server_default="true", nullable=False),
        sa.Column("drift_detected", sa.Boolean, server_default="false", nullable=False),
        sa.Column("last_synced_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )
    op.create_index("ix_infrastructure_states_deployment_id", "infrastructure_states", ["deployment_id"])


def downgrade() -> None:
    op.drop_table("infrastructure_states")
    op.drop_table("sbom_records")
    op.drop_table("deployment_logs")
    op.drop_table("notifications")
    op.drop_table("deployment_history")
    op.drop_table("deployments")
    op.drop_table("repository_group_members")
    op.drop_table("repository_groups")
    op.drop_table("repositories")
    op.drop_table("provider_credentials")
    op.drop_table("users")
