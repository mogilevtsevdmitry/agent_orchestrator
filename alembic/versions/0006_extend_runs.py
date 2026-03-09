"""Extend runs, steps + add log_events table.

Revision ID: 0006_extend_runs
Revises: 0005_extend_agents
Create Date: 2026-03-08
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006_extend_runs"
down_revision = "0005_extend_agents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Extend runs ──────────────────────────────────
    op.add_column("runs", sa.Column("pipeline_id", sa.String(36), nullable=True))
    op.add_column("runs", sa.Column("current_step_order", sa.Integer(), server_default="0"))
    op.add_column("runs", sa.Column("current_agent_id", sa.String(36), nullable=True))
    op.add_column("runs", sa.Column("blocked_reason", sa.Text(), nullable=True))
    op.add_column("runs", sa.Column("retry_count", sa.Integer(), server_default="0"))
    op.add_column("runs", sa.Column("resume_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("runs", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("runs", sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))

    # ── Extend steps ─────────────────────────────────
    op.add_column("steps", sa.Column("title", sa.String(255), server_default=""))
    op.add_column("steps", sa.Column("duration_ms", sa.Integer(), server_default="0"))
    op.add_column("steps", sa.Column("validation_status", sa.String(20), server_default=""))
    op.add_column("steps", sa.Column("output_summary", sa.Text(), server_default=""))
    op.add_column("steps", sa.Column("failure_reason", sa.Text(), nullable=True))

    # ── Create log_events table ──────────────────────
    op.create_table(
        "log_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False, index=True),
        sa.Column("step_id", sa.String(36), nullable=True, index=True),
        sa.Column("agent_id", sa.String(36), nullable=True),
        sa.Column("level", sa.String(10), nullable=False),
        sa.Column("event_type", sa.String(50), server_default=""),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("payload_json", JSONB, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            index=True,
        ),
    )


def downgrade() -> None:
    op.drop_table("log_events")

    # steps
    op.drop_column("steps", "failure_reason")
    op.drop_column("steps", "output_summary")
    op.drop_column("steps", "validation_status")
    op.drop_column("steps", "duration_ms")
    op.drop_column("steps", "title")

    # runs
    op.drop_column("runs", "finished_at")
    op.drop_column("runs", "started_at")
    op.drop_column("runs", "resume_at")
    op.drop_column("runs", "retry_count")
    op.drop_column("runs", "blocked_reason")
    op.drop_column("runs", "current_agent_id")
    op.drop_column("runs", "current_step_order")
    op.drop_column("runs", "pipeline_id")
