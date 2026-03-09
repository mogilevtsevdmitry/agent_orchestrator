"""Stage 2 operational maturity — enhance artifacts, approvals, ledger_events.

Revision ID: 0007_stage2
Revises: 0006_extend_runs
Create Date: 2026-03-09
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007_stage2"
down_revision = "0006_extend_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Artifacts: add agent_id + metadata_json ──────
    op.add_column("artifacts", sa.Column("agent_id", sa.String(36), nullable=True))
    op.add_column("artifacts", sa.Column("metadata_json", JSONB, server_default="{}"))

    # ── Approvals: add approval_type + request_payload ──
    op.add_column("approvals", sa.Column("approval_type", sa.String(50), server_default=""))
    op.add_column("approvals", sa.Column("request_payload", JSONB, server_default="{}"))
    op.add_column("approvals", sa.Column("agent_id", sa.String(36), nullable=True))

    # ── Ledger events: add agent_id + provider_id ────
    op.add_column("ledger_events", sa.Column("agent_id", sa.String(36), nullable=True))
    op.add_column("ledger_events", sa.Column("provider_id", sa.String(36), nullable=True))


def downgrade() -> None:
    op.drop_column("ledger_events", "provider_id")
    op.drop_column("ledger_events", "agent_id")
    op.drop_column("approvals", "agent_id")
    op.drop_column("approvals", "request_payload")
    op.drop_column("approvals", "approval_type")
    op.drop_column("artifacts", "metadata_json")
    op.drop_column("artifacts", "agent_id")
