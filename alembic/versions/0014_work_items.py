"""Add work items table.

Revision ID: 0014_work_items
Revises: 0013_run_hierarchy
Create Date: 2026-03-14
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0014_work_items"
down_revision = "0013_run_hierarchy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "work_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("parent_work_item_id", sa.String(length=36), nullable=True),
        sa.Column("root_work_item_id", sa.String(length=36), nullable=True),
        sa.Column("run_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("kind", sa.String(length=40), nullable=False, server_default="task"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("depends_on_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_work_items_workspace_id", "work_items", ["workspace_id"], unique=False)
    op.create_index("ix_work_items_parent_work_item_id", "work_items", ["parent_work_item_id"], unique=False)
    op.create_index("ix_work_items_root_work_item_id", "work_items", ["root_work_item_id"], unique=False)
    op.create_index("ix_work_items_run_id", "work_items", ["run_id"], unique=False)
    op.create_index("ix_work_items_kind", "work_items", ["kind"], unique=False)
    op.create_index("ix_work_items_status", "work_items", ["status"], unique=False)
    op.create_index("ix_work_items_created_at", "work_items", ["created_at"], unique=False)
    op.create_index(
        "ix_work_items_root_parent",
        "work_items",
        ["root_work_item_id", "parent_work_item_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_work_items_root_parent", table_name="work_items")
    op.drop_index("ix_work_items_created_at", table_name="work_items")
    op.drop_index("ix_work_items_status", table_name="work_items")
    op.drop_index("ix_work_items_kind", table_name="work_items")
    op.drop_index("ix_work_items_run_id", table_name="work_items")
    op.drop_index("ix_work_items_root_work_item_id", table_name="work_items")
    op.drop_index("ix_work_items_parent_work_item_id", table_name="work_items")
    op.drop_index("ix_work_items_workspace_id", table_name="work_items")
    op.drop_table("work_items")
