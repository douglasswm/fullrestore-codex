"""Add agent_sessions table for persistent agent state.

Revision ID: 20260123_000001
Revises: 20260122_000001
Create Date: 2026-01-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260123_000001"
down_revision: str | None = "20260122_000001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "deployment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("deployments.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Agent mode: 'ADVISOR' (read-only, plan only) or 'COMMANDER' (can apply)
        sa.Column("mode", sa.Text, server_default="ADVISOR", nullable=False),
        # Current status in the agent state machine
        sa.Column("status", sa.Text, server_default="initializing", nullable=False),
        # Agent memory (actions taken, errors encountered, context)
        sa.Column("memory", postgresql.JSONB, server_default="{}", nullable=False),
        # Last tool call details for resume
        sa.Column("last_tool_call", postgresql.JSONB, nullable=True),
        # Plan output for review
        sa.Column("plan_output", sa.Text, nullable=True),
        # Timestamps
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column(
            "expires_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("NOW() + INTERVAL '1 hour'"),
            nullable=False,
        ),
    )

    # Indexes
    op.create_index("ix_agent_sessions_user_id", "agent_sessions", ["user_id"])
    op.create_index("ix_agent_sessions_status", "agent_sessions", ["status"])
    op.create_index("ix_agent_sessions_expires_at", "agent_sessions", ["expires_at"])

    # Add CHECK constraints for data integrity (defense in depth)
    op.execute("""
        ALTER TABLE agent_sessions
        ADD CONSTRAINT agent_sessions_mode_check
        CHECK (mode IN ('ADVISOR', 'COMMANDER'))
    """)
    op.execute("""
        ALTER TABLE agent_sessions
        ADD CONSTRAINT agent_sessions_status_check
        CHECK (status IN (
            'initializing', 'planning', 'waiting_for_approval',
            'applying', 'completed', 'failed', 'expired'
        ))
    """)

    # Enable Row Level Security for user data isolation
    op.execute("ALTER TABLE agent_sessions ENABLE ROW LEVEL SECURITY")

    # Create RLS policy for user isolation
    # Users can only see/modify their own sessions
    op.execute("""
        CREATE POLICY agent_sessions_user_isolation ON agent_sessions
        FOR ALL
        USING (user_id = current_setting('app.current_user_id', true)::uuid)
        WITH CHECK (user_id = current_setting('app.current_user_id', true)::uuid)
    """)

    # Allow service role to bypass RLS for admin operations
    op.execute("""
        CREATE POLICY agent_sessions_service_bypass ON agent_sessions
        FOR ALL
        TO service_role
        USING (true)
        WITH CHECK (true)
    """)


def downgrade() -> None:
    # Drop RLS policies first
    op.execute("DROP POLICY IF EXISTS agent_sessions_service_bypass ON agent_sessions")
    op.execute("DROP POLICY IF EXISTS agent_sessions_user_isolation ON agent_sessions")
    op.execute("ALTER TABLE agent_sessions DISABLE ROW LEVEL SECURITY")
    op.drop_table("agent_sessions")
