"""Add decision traces table.

Revision ID: 0015_decision_traces
Revises: 0014_work_items
Create Date: 2026-03-14
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015_decision_traces"
down_revision = "0014_work_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "decision_traces",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("step_id", sa.String(length=36), nullable=True),
        sa.Column("decision_type", sa.String(length=50), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("reasoning", sa.Text(), nullable=False),
        sa.Column("alternatives", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("risk_level", sa.String(length=20), nullable=True),
        sa.Column("context", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("autonomy_mode", sa.String(length=20), nullable=False, server_default="assisted"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_decision_traces_run_id", "decision_traces", ["run_id"], unique=False)
    op.create_index("ix_decision_traces_decision_type", "decision_traces", ["decision_type"], unique=False)
    op.create_index("ix_decision_traces_created_at", "decision_traces", ["created_at"], unique=False)
    op.create_index(
        "ix_decision_traces_run_created",
        "decision_traces",
        ["run_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_decision_traces_run_created", table_name="decision_traces")
    op.drop_index("ix_decision_traces_created_at", table_name="decision_traces")
    op.drop_index("ix_decision_traces_decision_type", table_name="decision_traces")
    op.drop_index("ix_decision_traces_run_id", table_name="decision_traces")
    op.drop_table("decision_traces")
