"""Add Row Level Security policies for tenant isolation.

Revision ID: 20251220_000002
Revises: 20251220_000001
Create Date: 2025-12-20

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20251220_000002"
down_revision: Union[str, None] = "20251220_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable Row Level Security on all tables
    tables_with_user_id = [
        "users",
        "provider_credentials",
        "repositories",
        "repository_groups",
        "deployments",
        "notifications",
    ]

    for table in tables_with_user_id:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

    # Enable RLS on tables with indirect user relationship
    op.execute("ALTER TABLE deployment_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sbom_records ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE deployment_history ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE infrastructure_states ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE repository_group_members ENABLE ROW LEVEL SECURITY")

    # Create RLS policies for direct user_id tables
    # Note: These policies assume a function auth.uid() exists (Supabase pattern)
    # For non-Supabase deployments, these policies use the current_user_id session variable

    # Create helper function to get current user ID
    op.execute("""
        CREATE OR REPLACE FUNCTION current_user_id()
        RETURNS UUID AS $$
        BEGIN
            -- Try Supabase auth.uid() first, fallback to session variable
            BEGIN
                RETURN auth.uid();
            EXCEPTION WHEN undefined_function THEN
                RETURN NULLIF(current_setting('app.current_user_id', true), '')::UUID;
            END;
        END;
        $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)

    # Users table - users can only see their own record
    op.execute("""
        CREATE POLICY user_isolation ON users
            FOR ALL
            USING (id = current_user_id());
    """)

    # Provider credentials - users can only access their own credentials
    op.execute("""
        CREATE POLICY credentials_isolation ON provider_credentials
            FOR ALL
            USING (user_id = current_user_id());
    """)

    # Repositories - users can only access their own repositories
    op.execute("""
        CREATE POLICY repositories_isolation ON repositories
            FOR ALL
            USING (user_id = current_user_id());
    """)

    # Repository groups - users can only access their own groups
    op.execute("""
        CREATE POLICY groups_isolation ON repository_groups
            FOR ALL
            USING (user_id = current_user_id());
    """)

    # Deployments - users can only access their own deployments
    op.execute("""
        CREATE POLICY deployments_isolation ON deployments
            FOR ALL
            USING (user_id = current_user_id());
    """)

    # Notifications - users can only access their own notifications
    op.execute("""
        CREATE POLICY notifications_isolation ON notifications
            FOR ALL
            USING (user_id = current_user_id());
    """)

    # Deployment logs - users can only access logs for their deployments
    op.execute("""
        CREATE POLICY logs_isolation ON deployment_logs
            FOR ALL
            USING (
                deployment_id IN (
                    SELECT id FROM deployments WHERE user_id = current_user_id()
                )
            );
    """)

    # SBOM records - users can only access SBOMs for their deployments
    op.execute("""
        CREATE POLICY sbom_isolation ON sbom_records
            FOR ALL
            USING (
                deployment_id IN (
                    SELECT id FROM deployments WHERE user_id = current_user_id()
                )
            );
    """)

    # Deployment history - users can only access history for their deployments
    op.execute("""
        CREATE POLICY history_isolation ON deployment_history
            FOR ALL
            USING (
                deployment_id IN (
                    SELECT id FROM deployments WHERE user_id = current_user_id()
                )
            );
    """)

    # Infrastructure states - users can only access states for their deployments
    op.execute("""
        CREATE POLICY infrastructure_states_isolation ON infrastructure_states
            FOR ALL
            USING (
                deployment_id IN (
                    SELECT id FROM deployments WHERE user_id = current_user_id()
                )
            );
    """)

    # Repository group members - users can only access members for their groups
    op.execute("""
        CREATE POLICY group_members_isolation ON repository_group_members
            FOR ALL
            USING (
                group_id IN (
                    SELECT id FROM repository_groups WHERE user_id = current_user_id()
                )
            );
    """)


def downgrade() -> None:
    # Drop all RLS policies
    policies = [
        ("user_isolation", "users"),
        ("credentials_isolation", "provider_credentials"),
        ("repositories_isolation", "repositories"),
        ("groups_isolation", "repository_groups"),
        ("deployments_isolation", "deployments"),
        ("notifications_isolation", "notifications"),
        ("logs_isolation", "deployment_logs"),
        ("sbom_isolation", "sbom_records"),
        ("history_isolation", "deployment_history"),
        ("infrastructure_states_isolation", "infrastructure_states"),
        ("group_members_isolation", "repository_group_members"),
    ]

    for policy_name, table_name in policies:
        op.execute(f"DROP POLICY IF EXISTS {policy_name} ON {table_name}")

    # Disable RLS on all tables
    all_tables = [
        "users",
        "provider_credentials",
        "repositories",
        "repository_groups",
        "deployments",
        "notifications",
        "deployment_logs",
        "sbom_records",
        "deployment_history",
        "infrastructure_states",
        "repository_group_members",
    ]

    for table in all_tables:
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    # Drop helper function
    op.execute("DROP FUNCTION IF EXISTS current_user_id()")
