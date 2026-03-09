"""Extend agents table with management fields.

Revision ID: 0005_extend_agents
Revises: 0004_permission_profiles
Create Date: 2026-03-08
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_extend_agents"
down_revision = "0004_permission_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("slug", sa.String(255), nullable=True))
    op.add_column("agents", sa.Column("role", sa.String(100), server_default=""))
    op.add_column("agents", sa.Column("working_directory", sa.Text, server_default=""))
    op.add_column("agents", sa.Column("system_prompt", sa.Text, server_default=""))
    op.add_column("agents", sa.Column("prompt_source", sa.String(20), server_default="file"))
    op.add_column("agents", sa.Column("provider_id", sa.String(36), nullable=True))
    op.add_column("agents", sa.Column("model_name", sa.String(255), server_default=""))
    op.add_column("agents", sa.Column("temperature", sa.Float, server_default="0.3"))
    op.add_column("agents", sa.Column("max_tokens", sa.Integer, server_default="4096"))
    op.add_column("agents", sa.Column("enabled", sa.Boolean, server_default=sa.text("true")))
    op.add_column("agents", sa.Column("tags_json", JSONB, server_default="[]"))

    op.create_index("ix_agents_slug", "agents", ["slug"], unique=True)
    op.create_index("ix_agents_provider_id", "agents", ["provider_id"])
    op.create_index("ix_agents_enabled", "agents", ["enabled"])


def downgrade() -> None:
    op.drop_index("ix_agents_enabled", "agents")
    op.drop_index("ix_agents_provider_id", "agents")
    op.drop_index("ix_agents_slug", "agents")

    op.drop_column("agents", "tags_json")
    op.drop_column("agents", "enabled")
    op.drop_column("agents", "max_tokens")
    op.drop_column("agents", "temperature")
    op.drop_column("agents", "model_name")
    op.drop_column("agents", "provider_id")
    op.drop_column("agents", "prompt_source")
    op.drop_column("agents", "system_prompt")
    op.drop_column("agents", "working_directory")
    op.drop_column("agents", "role")
    op.drop_column("agents", "slug")
