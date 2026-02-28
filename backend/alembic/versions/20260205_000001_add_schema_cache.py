"""Add provider schema cache table.

Revision ID: 20260205_000001
Revises: 20260201_000001
Create Date: 2026-02-05

Creates the provider_schema_cache table for caching OpenTofu Registry
provider schemas with 24-hour TTL.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20260205_000001"
down_revision: Union[str, None] = "20260201_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create provider_schema_cache table
    op.create_table(
        "provider_schema_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("schema_json", postgresql.JSONB, nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    # Create indexes
    op.create_index(
        "idx_provider_schema_cache_provider",
        "provider_schema_cache",
        ["provider"],
    )
    op.create_index(
        "idx_provider_schema_cache_expires",
        "provider_schema_cache",
        ["expires_at"],
    )
    op.create_index(
        "idx_provider_schema_cache_unique",
        "provider_schema_cache",
        ["provider", "version"],
        unique=True,
    )


def downgrade() -> None:
    # Drop indexes
    op.drop_index("idx_provider_schema_cache_unique", table_name="provider_schema_cache")
    op.drop_index("idx_provider_schema_cache_expires", table_name="provider_schema_cache")
    op.drop_index("idx_provider_schema_cache_provider", table_name="provider_schema_cache")

    # Drop table
    op.drop_table("provider_schema_cache")
