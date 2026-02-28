"""Add agent_mode to chat_sessions for SDK agent mode support.

Revision ID: 20260128_000001
Revises: 20260125_235500
Create Date: 2026-01-28

Adds agent_mode column to chat_sessions table to support SDK Agent
mode switching (ADVISOR vs COMMANDER) within chat flow.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20260128_000001"
down_revision: Union[str, None] = "20260125_235500"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add agent_mode column with ADVISOR as default
    # This is separate from the existing 'mode' column (codebase_qa/deployment)
    # agent_mode controls whether the user can preview (ADVISOR) or apply (COMMANDER)
    op.add_column(
        "chat_sessions",
        sa.Column(
            "agent_mode",
            sa.Text,
            server_default="ADVISOR",
            nullable=False,
        ),
    )

    # Add constraint for valid values
    op.execute("""
        ALTER TABLE chat_sessions
        ADD CONSTRAINT ck_chat_sessions_agent_mode
        CHECK (agent_mode IN ('ADVISOR', 'COMMANDER'));
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE chat_sessions DROP CONSTRAINT IF EXISTS ck_chat_sessions_agent_mode;")
    op.drop_column("chat_sessions", "agent_mode")
