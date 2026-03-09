"""Add github connections table.

Revision ID: 0012_github_connections
Revises: 0011_pipeline_builder
Create Date: 2026-03-10
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0012_github_connections"
down_revision = "0011_pipeline_builder"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "github_connections",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("github_user_id", sa.Integer(), nullable=False),
        sa.Column("login", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("avatar_url", sa.Text(), nullable=False, server_default=""),
        sa.Column("html_url", sa.Text(), nullable=False, server_default=""),
        sa.Column("access_token", sa.Text(), nullable=False),
        sa.Column("token_type", sa.String(length=50), nullable=False, server_default="bearer"),
        sa.Column("scope", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("github_user_id"),
        sa.UniqueConstraint("login"),
    )
    op.create_index("ix_github_connections_github_user_id", "github_connections", ["github_user_id"], unique=True)
    op.create_index("ix_github_connections_login", "github_connections", ["login"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_github_connections_login", table_name="github_connections")
    op.drop_index("ix_github_connections_github_user_id", table_name="github_connections")
    op.drop_table("github_connections")
