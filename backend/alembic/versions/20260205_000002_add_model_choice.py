"""Add model_choice and terraform_reasoning to deployments.

Revision ID: 20260205_000002
Revises: 20260205_000001
Create Date: 2026-02-05

Adds columns for:
- model_choice: LLM model used for generation (sonnet/opus)
- terraform_reasoning: AI explanation of infrastructure decisions
- validation_result: JSON result from validation pipeline
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260205_000002"
down_revision: Union[str, None] = "20260205_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add model_choice column with default 'sonnet'
    op.add_column(
        "deployments",
        sa.Column(
            "model_choice",
            sa.String(16),
            nullable=True,
            server_default="sonnet",
        ),
    )

    # Add terraform_reasoning column for AI explanations
    op.add_column(
        "deployments",
        sa.Column(
            "terraform_reasoning",
            sa.Text(),
            nullable=True,
        ),
    )

    # Add validation_result column for pipeline results
    op.add_column(
        "deployments",
        sa.Column(
            "validation_result",
            postgresql.JSONB,
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("deployments", "validation_result")
    op.drop_column("deployments", "terraform_reasoning")
    op.drop_column("deployments", "model_choice")
