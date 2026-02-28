"""Add state storage configuration to users table.

Revision ID: 20260125_235500
Revises: 20260125_000001
Create Date: 2026-01-25

Phase 4: User-Owned State Storage

Allows users to configure their own S3-compatible storage for Terraform state,
eliminating shared state backend and supporting multi-tenant isolation.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260125_235500"
down_revision: Union[str, None] = "20260125_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add state storage configuration to users table
    # JSONB allows flexible storage config that can support multiple providers
    op.add_column(
        "users",
        sa.Column(
            "state_storage_config",
            postgresql.JSONB,
            nullable=True,
            comment="User-owned S3 state storage configuration (encrypted credentials)",
        ),
    )

    # Add onboarding tracking columns (Phase 5)
    op.add_column(
        "users",
        sa.Column(
            "onboarding_completed_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
            comment="When user completed onboarding wizard",
        ),
    )

    # Add GitHub App installation tracking (Phase 6)
    op.add_column(
        "users",
        sa.Column(
            "github_app_installation_id",
            sa.BigInteger,
            nullable=True,
            unique=True,
            comment="GitHub App installation ID for this user",
        ),
    )

    # Add index for installation lookup
    op.create_index(
        "ix_users_github_app_installation_id",
        "users",
        ["github_app_installation_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_users_github_app_installation_id")
    op.drop_column("users", "github_app_installation_id")
    op.drop_column("users", "onboarding_completed_at")
    op.drop_column("users", "state_storage_config")
