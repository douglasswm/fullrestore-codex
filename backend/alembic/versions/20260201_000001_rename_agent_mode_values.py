"""Rename agent_mode values from ADVISOR/COMMANDER to PLAN/APPLY.

Revision ID: 20260201_000001
Revises: 20260128_000002
Create Date: 2026-02-01

Updates the agent_mode column values and constraints to use the new
PLAN/APPLY terminology instead of ADVISOR/COMMANDER.

ADVISOR -> PLAN (read-only analysis mode)
COMMANDER -> APPLY (can apply infrastructure changes)
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20260201_000001"
down_revision: Union[str, None] = "20260128_000002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Drop the existing constraint
    op.execute(
        "ALTER TABLE chat_sessions DROP CONSTRAINT IF EXISTS ck_chat_sessions_agent_mode;"
    )

    # 2. Update existing values: ADVISOR -> PLAN, COMMANDER -> APPLY
    op.execute("UPDATE chat_sessions SET agent_mode = 'PLAN' WHERE agent_mode = 'ADVISOR';")
    op.execute("UPDATE chat_sessions SET agent_mode = 'APPLY' WHERE agent_mode = 'COMMANDER';")

    # 3. Update the default value
    op.execute("ALTER TABLE chat_sessions ALTER COLUMN agent_mode SET DEFAULT 'PLAN';")

    # 4. Add new constraint with updated values
    op.execute("""
        ALTER TABLE chat_sessions
        ADD CONSTRAINT ck_chat_sessions_agent_mode
        CHECK (agent_mode IN ('PLAN', 'APPLY'));
    """)


def downgrade() -> None:
    # 1. Drop the new constraint
    op.execute(
        "ALTER TABLE chat_sessions DROP CONSTRAINT IF EXISTS ck_chat_sessions_agent_mode;"
    )

    # 2. Revert values: PLAN -> ADVISOR, APPLY -> COMMANDER
    op.execute("UPDATE chat_sessions SET agent_mode = 'ADVISOR' WHERE agent_mode = 'PLAN';")
    op.execute("UPDATE chat_sessions SET agent_mode = 'COMMANDER' WHERE agent_mode = 'APPLY';")

    # 3. Revert the default value
    op.execute("ALTER TABLE chat_sessions ALTER COLUMN agent_mode SET DEFAULT 'ADVISOR';")

    # 4. Restore original constraint
    op.execute("""
        ALTER TABLE chat_sessions
        ADD CONSTRAINT ck_chat_sessions_agent_mode
        CHECK (agent_mode IN ('ADVISOR', 'COMMANDER'));
    """)
