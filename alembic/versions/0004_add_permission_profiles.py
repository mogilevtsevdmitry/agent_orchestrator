"""Add permission_profiles table and agents.permission_profile_id.

Revision ID: 0004_permission_profiles
Revises: 0003_providers
Create Date: 2026-03-08
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_permission_profiles"
down_revision = "0003_providers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "permission_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("slug", sa.String(255), nullable=False, unique=True),
        sa.Column("description", sa.Text, server_default=""),
        sa.Column("file_read_scope", sa.String(30), server_default="workspace_only"),
        sa.Column("file_write_scope", sa.String(30), server_default="none"),
        sa.Column("allowed_directories_json", JSONB, server_default="[]"),
        sa.Column("network_access_mode", sa.String(20), server_default="denied"),
        sa.Column("allowed_domains_json", JSONB, server_default="[]"),
        sa.Column("shell_access", sa.Boolean, server_default=sa.text("false")),
        sa.Column("tool_access_mode", sa.String(20), server_default="none"),
        sa.Column("allowed_tools_json", JSONB, server_default="[]"),
        sa.Column("requires_approval_for_write", sa.Boolean, server_default=sa.text("false")),
        sa.Column("requires_approval_for_network", sa.Boolean, server_default=sa.text("false")),
        sa.Column("enabled", sa.Boolean, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
    )
    op.create_index("ix_permission_profiles_slug", "permission_profiles", ["slug"], unique=True)

    op.add_column(
        "agents",
        sa.Column("permission_profile_id", sa.String(36), nullable=True),
    )
    op.create_index("ix_agents_permission_profile_id", "agents", ["permission_profile_id"])


def downgrade() -> None:
    op.drop_index("ix_agents_permission_profile_id", "agents")
    op.drop_column("agents", "permission_profile_id")
    op.drop_table("permission_profiles")
