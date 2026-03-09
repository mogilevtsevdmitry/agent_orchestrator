"""Add idempotency key to runs.

Revision ID: 0009_run_idempotency
Revises: 0008_knowledge
Create Date: 2026-03-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0009_run_idempotency"
down_revision = "0008_knowledge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.create_index(
        "ix_runs_workspace_idempotency_key",
        "runs",
        ["workspace_id", "idempotency_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_runs_workspace_idempotency_key", table_name="runs")
    op.drop_column("runs", "idempotency_key")
