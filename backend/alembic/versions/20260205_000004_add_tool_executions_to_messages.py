"""Add tool_executions JSONB column to chat_messages table.

Stores tool execution records for assistant messages to persist
tool calls after page refresh (Pulumi Neo UX pattern).

Revision ID: 20260205_000004
Revises: 20260205_000003
Create Date: 2026-02-05

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260205_000004"
down_revision: Union[str, None] = "20260205_000003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add tool_executions column to chat_messages table
    op.add_column(
        "chat_messages",
        sa.Column("tool_executions", postgresql.JSONB, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "tool_executions")
