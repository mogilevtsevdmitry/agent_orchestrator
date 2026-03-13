"""Add run hierarchy columns.

Revision ID: 0013_run_hierarchy
Revises: 0012_github_connections
Create Date: 2026-03-13
"""

from alembic import op
import sqlalchemy as sa

revision = "0013_run_hierarchy"
down_revision = "0012_github_connections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("parent_run_id", sa.String(length=36), nullable=True))
    op.add_column("runs", sa.Column("root_run_id", sa.String(length=36), nullable=True))
    op.create_index("ix_runs_parent_run_id", "runs", ["parent_run_id"], unique=False)
    op.create_index("ix_runs_root_run_id", "runs", ["root_run_id"], unique=False)
    op.execute("UPDATE runs SET root_run_id = id WHERE root_run_id IS NULL")


def downgrade() -> None:
    op.drop_index("ix_runs_root_run_id", table_name="runs")
    op.drop_index("ix_runs_parent_run_id", table_name="runs")
    op.drop_column("runs", "root_run_id")
    op.drop_column("runs", "parent_run_id")
