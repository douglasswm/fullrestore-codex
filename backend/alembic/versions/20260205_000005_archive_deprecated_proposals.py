"""Archive deprecated infrastructure_proposals and deployed_resources tables.

Revision ID: 20260205_000005
Revises: 20260205_000004
Create Date: 2026-02-05

Context Lake v2.0 migration: The InfrastructureProposal model and related
synthesizer code have been deprecated. AI now generates Terraform directly
via terraform_agent.py. These tables are archived (renamed) to preserve
historical data while indicating they're no longer in active use.

Also removes the current_proposal_id FK from chat_sessions as proposals
are no longer linked to sessions in the GitOps workflow.
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20260205_000005"
down_revision: Union[str, None] = "20260205_000004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ==========================================================================
    # Step 1: Remove FK from chat_sessions to infrastructure_proposals
    # ==========================================================================
    # Drop the FK constraint first (if exists)
    op.execute("""
        ALTER TABLE chat_sessions
        DROP CONSTRAINT IF EXISTS chat_sessions_current_proposal_id_fkey;
    """)

    # Drop the column
    op.drop_column("chat_sessions", "current_proposal_id")

    # ==========================================================================
    # Step 2: Archive deployed_resources (depends on infrastructure_proposals)
    # ==========================================================================
    # Drop RLS policies before renaming
    op.execute("DROP POLICY IF EXISTS deployed_resources_user_policy ON deployed_resources;")
    op.execute("DROP TRIGGER IF EXISTS update_deployed_resources_modtime ON deployed_resources;")

    # Rename table to indicate it's archived
    op.rename_table("deployed_resources", "archived_deployed_resources")

    # ==========================================================================
    # Step 3: Archive infrastructure_proposals
    # ==========================================================================
    # Drop RLS policies before renaming
    op.execute("DROP POLICY IF EXISTS proposals_user_delete_policy ON infrastructure_proposals;")
    op.execute("DROP POLICY IF EXISTS proposals_user_update_policy ON infrastructure_proposals;")
    op.execute("DROP POLICY IF EXISTS proposals_user_insert_policy ON infrastructure_proposals;")
    op.execute("DROP POLICY IF EXISTS proposals_user_select_policy ON infrastructure_proposals;")
    op.execute("DROP TRIGGER IF EXISTS update_proposals_modtime ON infrastructure_proposals;")

    # Rename table to indicate it's archived
    op.rename_table("infrastructure_proposals", "archived_infrastructure_proposals")

    # Rename indexes to match new table name (optional but cleaner)
    op.execute("ALTER INDEX IF EXISTS ix_proposals_session_id RENAME TO ix_archived_proposals_session_id;")
    op.execute("ALTER INDEX IF EXISTS ix_proposals_status RENAME TO ix_archived_proposals_status;")
    op.execute("ALTER INDEX IF EXISTS ix_proposals_created_at RENAME TO ix_archived_proposals_created_at;")
    op.execute("ALTER INDEX IF EXISTS ix_deployed_resources_proposal_id RENAME TO ix_archived_deployed_resources_proposal_id;")
    op.execute("ALTER INDEX IF EXISTS ix_deployed_resources_do_id RENAME TO ix_archived_deployed_resources_do_id;")


def downgrade() -> None:
    # Rename tables back
    op.rename_table("archived_infrastructure_proposals", "infrastructure_proposals")
    op.rename_table("archived_deployed_resources", "deployed_resources")

    # Rename indexes back
    op.execute("ALTER INDEX IF EXISTS ix_archived_proposals_session_id RENAME TO ix_proposals_session_id;")
    op.execute("ALTER INDEX IF EXISTS ix_archived_proposals_status RENAME TO ix_proposals_status;")
    op.execute("ALTER INDEX IF EXISTS ix_archived_proposals_created_at RENAME TO ix_proposals_created_at;")
    op.execute("ALTER INDEX IF EXISTS ix_archived_deployed_resources_proposal_id RENAME TO ix_deployed_resources_proposal_id;")
    op.execute("ALTER INDEX IF EXISTS ix_archived_deployed_resources_do_id RENAME TO ix_deployed_resources_do_id;")

    # Re-add column to chat_sessions
    op.execute("""
        ALTER TABLE chat_sessions
        ADD COLUMN current_proposal_id UUID REFERENCES infrastructure_proposals(id) ON DELETE SET NULL;
    """)

    # Re-add triggers
    op.execute("""
        CREATE TRIGGER update_proposals_modtime
        BEFORE UPDATE ON infrastructure_proposals
        FOR EACH ROW EXECUTE FUNCTION update_modified_column();
    """)

    op.execute("""
        CREATE TRIGGER update_deployed_resources_modtime
        BEFORE UPDATE ON deployed_resources
        FOR EACH ROW EXECUTE FUNCTION update_modified_column();
    """)

    # Re-add RLS for infrastructure_proposals
    op.execute("ALTER TABLE infrastructure_proposals ENABLE ROW LEVEL SECURITY;")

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

    # Re-add RLS for deployed_resources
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
