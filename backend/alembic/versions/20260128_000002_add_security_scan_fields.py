"""Add security scan fields to deployments table.

Revision ID: 20260128_000002
Revises: 20260128_000001
Create Date: 2026-01-28

Adds fields to track security scan status for deployments:
- security_scan_status: passed, warning, error, unavailable, or null (pending)
- security_issues_count: number of security issues found
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20260128_000002"
down_revision: Union[str, None] = "20260128_000001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add security scan status field
    # Values: 'passed', 'warning', 'error', 'unavailable', or NULL (pending)
    op.add_column(
        "deployments",
        sa.Column("security_scan_status", sa.String(20), nullable=True),
    )
    # Add security issues count
    op.add_column(
        "deployments",
        sa.Column("security_issues_count", sa.Integer, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("deployments", "security_issues_count")
    op.drop_column("deployments", "security_scan_status")
