"""Add auto_deploy_enabled column to deployments.

Revision ID: 20251220_000003
Revises: 20251220_000002
Create Date: 2025-12-20

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20251220_000003"
down_revision: Union[str, None] = "20251220_000002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add auto_deploy_enabled column to deployments table
    op.add_column(
        "deployments",
        sa.Column("auto_deploy_enabled", sa.Boolean, server_default="false", nullable=False),
    )

    # Add branch column to track which branch the deployment is from
    op.add_column(
        "deployments",
        sa.Column("branch", sa.Text, server_default="main", nullable=False),
    )

    # Create partial index for efficient lookup of auto-deploy eligible deployments
    op.create_index(
        "ix_deployments_auto_deploy",
        "deployments",
        ["repository_id", "auto_deploy_enabled"],
        postgresql_where=sa.text("auto_deploy_enabled = true AND status = 'live'"),
    )


def downgrade() -> None:
    op.drop_index("ix_deployments_auto_deploy", table_name="deployments")
    op.drop_column("deployments", "branch")
    op.drop_column("deployments", "auto_deploy_enabled")
