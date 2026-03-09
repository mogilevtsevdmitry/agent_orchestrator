"""Add provider API key column.

Revision ID: 0010_provider_api_key
Revises: 0009_run_idempotency
Create Date: 2026-03-09
"""

import sqlalchemy as sa

from alembic import op

revision = "0010_provider_api_key"
down_revision = "0009_run_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "providers",
        sa.Column("api_key", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("providers", "api_key")
