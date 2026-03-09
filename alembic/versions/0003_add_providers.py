"""Add providers and provider_models tables.

Revision ID: 0003_providers
Revises: 0002_workspaces
Create Date: 2026-03-08
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_providers"
down_revision = "0002_workspaces"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "providers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("slug", sa.String(255), nullable=False, unique=True),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("base_url", sa.Text, server_default=""),
        sa.Column("auth_mode", sa.String(20), server_default="api_key"),
        sa.Column("api_key_ref", sa.Text, server_default=""),
        sa.Column("enabled", sa.Boolean, server_default=sa.text("true")),
        sa.Column("is_default", sa.Boolean, server_default=sa.text("false")),
        sa.Column("health_status", sa.String(20), server_default="unknown"),
        sa.Column("last_health_check_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_health_error", sa.Text, nullable=True),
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
    op.create_index("ix_providers_slug", "providers", ["slug"], unique=True)
    op.create_index("ix_providers_is_default", "providers", ["is_default"])

    op.create_table(
        "provider_models",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider_id", sa.String(36), nullable=False),
        sa.Column("model_name", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(255), server_default=""),
        sa.Column("enabled", sa.Boolean, server_default=sa.text("true")),
        sa.Column("is_default", sa.Boolean, server_default=sa.text("false")),
        sa.Column("metadata_json", JSONB, server_default="{}"),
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
        sa.ForeignKeyConstraint(["provider_id"], ["providers.id"]),
    )
    op.create_index(
        "ix_provider_models_unique",
        "provider_models",
        ["provider_id", "model_name"],
        unique=True,
    )
    op.create_index("ix_provider_models_provider_id", "provider_models", ["provider_id"])


def downgrade() -> None:
    op.drop_table("provider_models")
    op.drop_table("providers")
