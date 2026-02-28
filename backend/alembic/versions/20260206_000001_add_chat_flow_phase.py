"""Add chat_flow_phase to chat_sessions for Neo two-phase flow.

Revision ID: 20260206_000001
Revises: 20260205_000006
Create Date: 2026-02-06

Tracks which phase the chat deployment flow is in:
- NULL: no active flow
- "plan_generated": Phase 1 complete, awaiting plan approval
- "terraform_generated": Phase 2 complete, awaiting PR approval
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20260206_000001"
down_revision: Union[str, None] = "20260205_000006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chat_sessions",
        sa.Column(
            "chat_flow_phase",
            sa.String(50),
            nullable=True,
            server_default=None,
        ),
    )


def downgrade() -> None:
    op.drop_column("chat_sessions", "chat_flow_phase")
