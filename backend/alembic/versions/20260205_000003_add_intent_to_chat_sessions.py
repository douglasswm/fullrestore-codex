"""Add intent fields to chat_sessions for GitOps workflow.

Revision ID: 20260205_000003
Revises: 20260205_000002
Create Date: 2026-02-05

Adds columns for Context Lake / GitOps migration:
- current_intent: JSON storage of DeploymentIntent
- target_repository: GitOps target repo (owner/repo)
- plan_approved: Whether the plan has been approved
- plan_approved_at: Timestamp of plan approval
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260205_000003"
down_revision: Union[str, None] = "20260205_000002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add current_intent column for storing DeploymentIntent as JSON
    op.add_column(
        "chat_sessions",
        sa.Column(
            "current_intent",
            postgresql.JSONB,
            nullable=True,
        ),
    )

    # Add target_repository column for GitOps target
    op.add_column(
        "chat_sessions",
        sa.Column(
            "target_repository",
            sa.String(255),
            nullable=True,
        ),
    )

    # Add plan_approved column with default False
    op.add_column(
        "chat_sessions",
        sa.Column(
            "plan_approved",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )

    # Add plan_approved_at timestamp
    op.add_column(
        "chat_sessions",
        sa.Column(
            "plan_approved_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("chat_sessions", "plan_approved_at")
    op.drop_column("chat_sessions", "plan_approved")
    op.drop_column("chat_sessions", "target_repository")
    op.drop_column("chat_sessions", "current_intent")
