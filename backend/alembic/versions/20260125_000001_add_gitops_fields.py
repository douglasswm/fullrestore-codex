"""Add GitOps fields to deployments table.

Revision ID: 20260125_000001
Revises: 20260123_000001
Create Date: 2026-01-25

Adds fields to support GitOps workflow where Terraform is committed to Git
and applied via Atlantis PR-based workflow.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20260125_000001"
down_revision: Union[str, None] = "20260123_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add GitOps fields to deployments table
    op.add_column(
        "deployments",
        sa.Column("use_gitops", sa.Boolean, server_default="false", nullable=False),
    )
    op.add_column(
        "deployments",
        sa.Column("gitops_branch", sa.Text, nullable=True),
    )
    op.add_column(
        "deployments",
        sa.Column("pull_request_number", sa.Integer, nullable=True),
    )
    op.add_column(
        "deployments",
        sa.Column("pull_request_url", sa.Text, nullable=True),
    )
    op.add_column(
        "deployments",
        sa.Column(
            "pull_request_status",
            sa.Text,
            nullable=True,
        ),  # open, merged, closed
    )
    op.add_column(
        "deployments",
        sa.Column("last_plan_output", sa.Text, nullable=True),
    )
    op.add_column(
        "deployments",
        sa.Column("last_plan_status", sa.Text, nullable=True),  # success, failure
    )
    op.add_column(
        "deployments",
        sa.Column("correction_attempts", sa.Integer, server_default="0", nullable=False),
    )

    # Index for PR lookups
    op.create_index(
        "ix_deployments_pr_number",
        "deployments",
        ["pull_request_number"],
        unique=False,
    )
    op.create_index(
        "ix_deployments_use_gitops",
        "deployments",
        ["use_gitops"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_deployments_use_gitops", table_name="deployments")
    op.drop_index("ix_deployments_pr_number", table_name="deployments")
    op.drop_column("deployments", "correction_attempts")
    op.drop_column("deployments", "last_plan_status")
    op.drop_column("deployments", "last_plan_output")
    op.drop_column("deployments", "pull_request_status")
    op.drop_column("deployments", "pull_request_url")
    op.drop_column("deployments", "pull_request_number")
    op.drop_column("deployments", "gitops_branch")
    op.drop_column("deployments", "use_gitops")
