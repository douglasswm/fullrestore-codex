"""Add terraform_result, terraform_files to chat_sessions and components to chat_messages.

Revision ID: 20260205_000006
Revises: 20260205_000005
Create Date: 2026-02-05

Context Lake v2.0 single-pass architecture:
- terraform_result: Stores TerraformGenerationResult metadata (reasoning, cost, resources)
- terraform_files: Stores generated Terraform HCL files
- components: Stores Neo-style rich UI components (plan summary, file changes, PR card)

These fields support the grounded Terraform generation flow where AI generates
Terraform directly via Context Lake + TerraformAgent, and rich components are
persisted in chat for the Neo-style UX.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260205_000006"
down_revision: Union[str, None] = "20260205_000005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add terraform_result to chat_sessions (stores metadata)
    op.add_column(
        "chat_sessions",
        sa.Column(
            "terraform_result",
            postgresql.JSONB,
            nullable=True,
        ),
    )

    # Add terraform_files to chat_sessions (stores HCL files)
    op.add_column(
        "chat_sessions",
        sa.Column(
            "terraform_files",
            postgresql.JSONB,
            nullable=True,
        ),
    )

    # Add components to chat_messages (Neo-style rich UI components)
    op.add_column(
        "chat_messages",
        sa.Column(
            "components",
            postgresql.JSONB,
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "components")
    op.drop_column("chat_sessions", "terraform_files")
    op.drop_column("chat_sessions", "terraform_result")
