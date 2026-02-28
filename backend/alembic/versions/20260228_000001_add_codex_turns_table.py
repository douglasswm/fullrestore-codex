"""Add codex_turns table for durable Codex App Server turn tracking.

Revision ID: 20260228_000001
Revises: 20260206_000001
Create Date: 2026-02-28
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260228_000001"
down_revision: Union[str, None] = "20260206_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "codex_turns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "thread_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="running"),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("user_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assistant_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'failed', 'cancelled')",
            name="ck_codex_turns_status",
        ),
    )
    op.create_index("ix_codex_turns_user_id", "codex_turns", ["user_id"])
    op.create_index("ix_codex_turns_thread_id", "codex_turns", ["thread_id"])
    op.create_index("ix_codex_turns_status", "codex_turns", ["status"])


def downgrade() -> None:
    op.drop_index("ix_codex_turns_status", table_name="codex_turns")
    op.drop_index("ix_codex_turns_thread_id", table_name="codex_turns")
    op.drop_index("ix_codex_turns_user_id", table_name="codex_turns")
    op.drop_table("codex_turns")
