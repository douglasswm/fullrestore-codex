"""Add infrastructure proposals tables for conversational deployment.

Revision ID: 20260122_000001
Revises: 20260121_000001
Create Date: 2026-01-22

Includes:
- infrastructure_proposals table with RLS policies
- deployed_resources table for tracking
- chat_sessions extensions for deployment mode
- Audit columns and triggers
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260122_000001"
down_revision: Union[str, None] = "20260121_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ==========================================================================
    # Create updated_at trigger function (idempotent)
    # ==========================================================================
    op.execute("""
        CREATE OR REPLACE FUNCTION update_modified_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    # ==========================================================================
    # Infrastructure Proposals table
    # ==========================================================================
    op.create_table(
        "infrastructure_proposals",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("repository_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=False),
        sa.Column("resources", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("vpc_resources", postgresql.JSONB, server_default="[]"),
        sa.Column("firewall_resources", postgresql.JSONB, server_default="[]"),
        sa.Column("monitoring_resources", postgresql.JSONB, server_default="[]"),
        sa.Column("total_monthly_cost_usd", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("cost_breakdown", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("optimization_suggestions", postgresql.JSONB, server_default="[]"),
        sa.Column("security_recommendations", postgresql.JSONB, server_default="[]"),
        sa.Column("status", sa.Text, server_default="draft", nullable=False),
        sa.Column(
            "deployment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("deployments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("terraform_state_key", sa.Text, nullable=True),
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
        # Audit columns
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "modified_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        # Status constraint for valid state transitions
        sa.CheckConstraint(
            "status IN ('draft', 'accepted', 'deploying', 'deployed', 'failed', 'updating')",
            name="ck_proposals_valid_status",
        ),
    )

    # Indexes
    op.create_index("ix_proposals_session_id", "infrastructure_proposals", ["session_id"])
    op.create_index("ix_proposals_status", "infrastructure_proposals", ["status"])
    op.create_index("ix_proposals_created_at", "infrastructure_proposals", [sa.text("created_at DESC")])

    # Updated_at trigger
    op.execute("""
        CREATE TRIGGER update_proposals_modtime
        BEFORE UPDATE ON infrastructure_proposals
        FOR EACH ROW EXECUTE FUNCTION update_modified_column();
    """)

    # ==========================================================================
    # Row Level Security for infrastructure_proposals
    # ==========================================================================
    op.execute("ALTER TABLE infrastructure_proposals ENABLE ROW LEVEL SECURITY;")

    # Policy: Users can only see proposals from their own chat sessions
    op.execute("""
        CREATE POLICY proposals_user_select_policy ON infrastructure_proposals
        FOR SELECT
        USING (
            session_id IN (
                SELECT id FROM chat_sessions
                WHERE user_id = current_setting('app.current_user_id', true)::uuid
            )
        );
    """)

    # Policy: Users can only insert proposals for their own chat sessions
    op.execute("""
        CREATE POLICY proposals_user_insert_policy ON infrastructure_proposals
        FOR INSERT
        WITH CHECK (
            session_id IN (
                SELECT id FROM chat_sessions
                WHERE user_id = current_setting('app.current_user_id', true)::uuid
            )
        );
    """)

    # Policy: Users can only update their own proposals
    op.execute("""
        CREATE POLICY proposals_user_update_policy ON infrastructure_proposals
        FOR UPDATE
        USING (
            session_id IN (
                SELECT id FROM chat_sessions
                WHERE user_id = current_setting('app.current_user_id', true)::uuid
            )
        );
    """)

    # Policy: Users can only delete their own proposals
    op.execute("""
        CREATE POLICY proposals_user_delete_policy ON infrastructure_proposals
        FOR DELETE
        USING (
            session_id IN (
                SELECT id FROM chat_sessions
                WHERE user_id = current_setting('app.current_user_id', true)::uuid
            )
        );
    """)

    # ==========================================================================
    # Deployed Resources table
    # ==========================================================================
    op.create_table(
        "deployed_resources",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column(
            "proposal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("infrastructure_proposals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resource_id", sa.Text, nullable=False),
        sa.Column("do_resource_id", sa.Text, nullable=True),
        sa.Column("resource_type", sa.Text, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("spec", postgresql.JSONB, nullable=False),
        sa.Column("status", sa.Text, server_default="active", nullable=False),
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
        sa.CheckConstraint(
            "status IN ('active', 'updating', 'deleting', 'deleted')",
            name="ck_deployed_resources_valid_status",
        ),
    )

    # Indexes
    op.create_index("ix_deployed_resources_proposal_id", "deployed_resources", ["proposal_id"])
    op.create_index("ix_deployed_resources_do_id", "deployed_resources", ["do_resource_id"])

    # Updated_at trigger
    op.execute("""
        CREATE TRIGGER update_deployed_resources_modtime
        BEFORE UPDATE ON deployed_resources
        FOR EACH ROW EXECUTE FUNCTION update_modified_column();
    """)

    # RLS for deployed_resources (inherits from proposal ownership)
    op.execute("ALTER TABLE deployed_resources ENABLE ROW LEVEL SECURITY;")

    op.execute("""
        CREATE POLICY deployed_resources_user_policy ON deployed_resources
        FOR ALL
        USING (
            proposal_id IN (
                SELECT ip.id FROM infrastructure_proposals ip
                JOIN chat_sessions cs ON ip.session_id = cs.id
                WHERE cs.user_id = current_setting('app.current_user_id', true)::uuid
            )
        );
    """)

    # ==========================================================================
    # Extend chat_sessions table
    # ==========================================================================
    op.add_column(
        "chat_sessions",
        sa.Column(
            "selected_repository_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            server_default="{}",
            nullable=False,
        ),
    )
    op.add_column(
        "chat_sessions",
        sa.Column(
            "current_proposal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("infrastructure_proposals.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "chat_sessions",
        sa.Column("mode", sa.Text, server_default="codebase_qa", nullable=False),
    )
    op.add_column(
        "chat_sessions",
        sa.Column(
            "active_deployment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("deployments.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    # Mode constraint
    op.execute("""
        ALTER TABLE chat_sessions
        ADD CONSTRAINT ck_chat_sessions_valid_mode
        CHECK (mode IN ('codebase_qa', 'deployment'));
    """)


def downgrade() -> None:
    # Drop chat_sessions extensions
    op.execute("ALTER TABLE chat_sessions DROP CONSTRAINT IF EXISTS ck_chat_sessions_valid_mode;")
    op.drop_column("chat_sessions", "active_deployment_id")
    op.drop_column("chat_sessions", "mode")
    op.drop_column("chat_sessions", "current_proposal_id")
    op.drop_column("chat_sessions", "selected_repository_ids")

    # Drop deployed_resources
    op.execute("DROP POLICY IF EXISTS deployed_resources_user_policy ON deployed_resources;")
    op.execute("DROP TRIGGER IF EXISTS update_deployed_resources_modtime ON deployed_resources;")
    op.drop_table("deployed_resources")

    # Drop infrastructure_proposals
    op.execute("DROP POLICY IF EXISTS proposals_user_delete_policy ON infrastructure_proposals;")
    op.execute("DROP POLICY IF EXISTS proposals_user_update_policy ON infrastructure_proposals;")
    op.execute("DROP POLICY IF EXISTS proposals_user_insert_policy ON infrastructure_proposals;")
    op.execute("DROP POLICY IF EXISTS proposals_user_select_policy ON infrastructure_proposals;")
    op.execute("DROP TRIGGER IF EXISTS update_proposals_modtime ON infrastructure_proposals;")
    op.drop_table("infrastructure_proposals")

    # Note: We don't drop the update_modified_column function as it may be used elsewhere
