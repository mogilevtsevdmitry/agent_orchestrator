"""Add pipeline builder data model.

Revision ID: 0011_pipeline_builder
Revises: 0010_provider_api_key
Create Date: 2026-03-10
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011_pipeline_builder"
down_revision = "0010_provider_api_key"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pipeline_definitions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("is_template", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_by", sa.String(length=255), nullable=False, server_default="system"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pipeline_definitions_workspace_id", "pipeline_definitions", ["workspace_id"], unique=False)
    op.create_index("ix_pipeline_definitions_status", "pipeline_definitions", ["status"], unique=False)
    op.create_index("ix_pipeline_definitions_is_template", "pipeline_definitions", ["is_template"], unique=False)
    op.create_index(
        "ix_pipeline_definitions_workspace_name",
        "pipeline_definitions",
        ["workspace_id", "name"],
        unique=False,
    )

    op.create_table(
        "pipeline_nodes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("pipeline_id", sa.String(length=36), nullable=False),
        sa.Column("type", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("position_x", sa.Float(), nullable=False, server_default="0"),
        sa.Column("position_y", sa.Float(), nullable=False, server_default="0"),
        sa.Column("config_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pipeline_nodes_pipeline_id", "pipeline_nodes", ["pipeline_id"], unique=False)
    op.create_index("ix_pipeline_nodes_type", "pipeline_nodes", ["type"], unique=False)

    op.create_table(
        "pipeline_edges",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("pipeline_id", sa.String(length=36), nullable=False),
        sa.Column("source_node_id", sa.String(length=36), nullable=False),
        sa.Column("target_node_id", sa.String(length=36), nullable=False),
        sa.Column("transition_type", sa.String(length=40), nullable=False, server_default="on_success"),
        sa.Column("condition_expression", sa.Text(), nullable=True),
        sa.Column("label", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pipeline_edges_pipeline_id", "pipeline_edges", ["pipeline_id"], unique=False)
    op.create_index("ix_pipeline_edges_source_node_id", "pipeline_edges", ["source_node_id"], unique=False)
    op.create_index("ix_pipeline_edges_target_node_id", "pipeline_edges", ["target_node_id"], unique=False)
    op.create_index(
        "ix_pipeline_edges_source_transition",
        "pipeline_edges",
        ["pipeline_id", "source_node_id", "transition_type"],
        unique=False,
    )

    op.create_table(
        "pipeline_node_executions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("pipeline_run_id", sa.String(length=36), nullable=False),
        sa.Column("node_id", sa.String(length=36), nullable=False),
        sa.Column("agent_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("input_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("error_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_pipeline_node_executions_pipeline_run_id",
        "pipeline_node_executions",
        ["pipeline_run_id"],
        unique=False,
    )
    op.create_index("ix_pipeline_node_executions_node_id", "pipeline_node_executions", ["node_id"], unique=False)
    op.create_index("ix_pipeline_node_executions_agent_id", "pipeline_node_executions", ["agent_id"], unique=False)
    op.create_index("ix_pipeline_node_executions_status", "pipeline_node_executions", ["status"], unique=False)
    op.create_index(
        "ix_pipeline_node_executions_run_node",
        "pipeline_node_executions",
        ["pipeline_run_id", "node_id"],
        unique=False,
    )

    op.create_table(
        "pipeline_transition_history",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("pipeline_run_id", sa.String(length=36), nullable=False),
        sa.Column("edge_id", sa.String(length=36), nullable=True),
        sa.Column("from_node_id", sa.String(length=36), nullable=False),
        sa.Column("to_node_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_pipeline_transition_history_pipeline_run_id",
        "pipeline_transition_history",
        ["pipeline_run_id"],
        unique=False,
    )
    op.create_index("ix_pipeline_transition_history_edge_id", "pipeline_transition_history", ["edge_id"], unique=False)
    op.create_index(
        "ix_pipeline_transition_history_from_node_id",
        "pipeline_transition_history",
        ["from_node_id"],
        unique=False,
    )
    op.create_index(
        "ix_pipeline_transition_history_to_node_id",
        "pipeline_transition_history",
        ["to_node_id"],
        unique=False,
    )
    op.create_index(
        "ix_pipeline_transition_history_created_at",
        "pipeline_transition_history",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_pipeline_transition_history_created_at", table_name="pipeline_transition_history")
    op.drop_index("ix_pipeline_transition_history_to_node_id", table_name="pipeline_transition_history")
    op.drop_index("ix_pipeline_transition_history_from_node_id", table_name="pipeline_transition_history")
    op.drop_index("ix_pipeline_transition_history_edge_id", table_name="pipeline_transition_history")
    op.drop_index("ix_pipeline_transition_history_pipeline_run_id", table_name="pipeline_transition_history")
    op.drop_table("pipeline_transition_history")

    op.drop_index("ix_pipeline_node_executions_run_node", table_name="pipeline_node_executions")
    op.drop_index("ix_pipeline_node_executions_status", table_name="pipeline_node_executions")
    op.drop_index("ix_pipeline_node_executions_agent_id", table_name="pipeline_node_executions")
    op.drop_index("ix_pipeline_node_executions_node_id", table_name="pipeline_node_executions")
    op.drop_index("ix_pipeline_node_executions_pipeline_run_id", table_name="pipeline_node_executions")
    op.drop_table("pipeline_node_executions")

    op.drop_index("ix_pipeline_edges_source_transition", table_name="pipeline_edges")
    op.drop_index("ix_pipeline_edges_target_node_id", table_name="pipeline_edges")
    op.drop_index("ix_pipeline_edges_source_node_id", table_name="pipeline_edges")
    op.drop_index("ix_pipeline_edges_pipeline_id", table_name="pipeline_edges")
    op.drop_table("pipeline_edges")

    op.drop_index("ix_pipeline_nodes_type", table_name="pipeline_nodes")
    op.drop_index("ix_pipeline_nodes_pipeline_id", table_name="pipeline_nodes")
    op.drop_table("pipeline_nodes")

    op.drop_index("ix_pipeline_definitions_workspace_name", table_name="pipeline_definitions")
    op.drop_index("ix_pipeline_definitions_is_template", table_name="pipeline_definitions")
    op.drop_index("ix_pipeline_definitions_status", table_name="pipeline_definitions")
    op.drop_index("ix_pipeline_definitions_workspace_id", table_name="pipeline_definitions")
    op.drop_table("pipeline_definitions")
