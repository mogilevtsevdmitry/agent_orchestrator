"""Stage 3 — Knowledge Layer tables.

Revision ID: 0008_knowledge
Revises: 0007_stage2
Create Date: 2026-03-09
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008_knowledge"
down_revision = "0007_stage2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── knowledge_sources ──────────────────────────────
    op.create_table(
        "knowledge_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), nullable=True, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), nullable=False, unique=True),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("source_uri", sa.Text, server_default=""),
        sa.Column("root_path", sa.Text, server_default=""),
        sa.Column("description", sa.Text, server_default=""),
        sa.Column("sync_mode", sa.String(20), server_default="manual"),
        sa.Column("include_patterns", JSONB, server_default="[]"),
        sa.Column("exclude_patterns", JSONB, server_default="[]"),
        sa.Column("file_type_allowlist", JSONB, server_default="[]"),
        sa.Column("max_file_size_bytes", sa.Integer, server_default="10485760"),
        sa.Column("allow_hidden_files", sa.Boolean, server_default="false"),
        sa.Column("is_enabled", sa.Boolean, server_default="true"),
        sa.Column("last_scanned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text, nullable=True),
        sa.Column("documents_count", sa.Integer, server_default="0"),
        sa.Column("chunks_count", sa.Integer, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── knowledge_documents ────────────────────────────
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_id", sa.String(36), nullable=False, index=True),
        sa.Column("workspace_id", sa.String(36), nullable=True, index=True),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("relative_path", sa.Text, server_default=""),
        sa.Column("name", sa.String(500), server_default=""),
        sa.Column("extension", sa.String(50), server_default=""),
        sa.Column("mime_type", sa.String(100), server_default="text/plain"),
        sa.Column("checksum", sa.String(64), server_default=""),
        sa.Column("size_bytes", sa.Integer, server_default="0"),
        sa.Column("status", sa.String(20), server_default="pending"),
        sa.Column("title", sa.String(500), server_default=""),
        sa.Column("raw_text_length", sa.Integer, server_default="0"),
        sa.Column("normalized_text_length", sa.Integer, server_default="0"),
        sa.Column("section_count", sa.Integer, server_default="0"),
        sa.Column("chunks_count", sa.Integer, server_default="0"),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── knowledge_chunks ───────────────────────────────
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), nullable=False, index=True),
        sa.Column("source_id", sa.String(36), nullable=False, index=True),
        sa.Column("workspace_id", sa.String(36), nullable=True, index=True),
        sa.Column("chunk_index", sa.Integer, server_default="0"),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("token_count", sa.Integer, server_default="0"),
        sa.Column("char_count", sa.Integer, server_default="0"),
        sa.Column("section_path", sa.Text, server_default=""),
        sa.Column("heading_context", sa.Text, server_default=""),
        sa.Column("language", sa.String(10), server_default=""),
        sa.Column("metadata_json", JSONB, server_default="{}"),
        sa.Column("embedding_status", sa.String(20), server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── knowledge_embeddings ───────────────────────────
    op.create_table(
        "knowledge_embeddings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("chunk_id", sa.String(36), nullable=False, index=True),
        sa.Column("embedding_model", sa.String(255), server_default=""),
        sa.Column("vector_dimensions", sa.Integer, server_default="0"),
        sa.Column("embedding_vector", JSONB, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── ingestion_jobs ─────────────────────────────────
    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), nullable=True, index=True),
        sa.Column("source_id", sa.String(36), nullable=False, index=True),
        sa.Column("job_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("documents_discovered", sa.Integer, server_default="0"),
        sa.Column("documents_processed", sa.Integer, server_default="0"),
        sa.Column("documents_failed", sa.Integer, server_default="0"),
        sa.Column("chunks_created", sa.Integer, server_default="0"),
        sa.Column("chunks_updated", sa.Integer, server_default="0"),
        sa.Column("embeddings_created", sa.Integer, server_default="0"),
        sa.Column("error_summary", sa.Text, nullable=True),
        sa.Column("triggered_by", sa.String(100), server_default="manual"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── retrieval_profiles ─────────────────────────────
    op.create_table(
        "retrieval_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("slug", sa.String(255), nullable=False, unique=True),
        sa.Column("description", sa.Text, server_default=""),
        sa.Column("search_mode", sa.String(30), server_default="semantic"),
        sa.Column("top_k", sa.Integer, server_default="10"),
        sa.Column("max_context_tokens", sa.Integer, server_default="4000"),
        sa.Column("source_scope_mode", sa.String(30), server_default="workspace"),
        sa.Column("allowed_source_ids_json", JSONB, server_default="[]"),
        sa.Column("reranking_enabled", sa.Boolean, server_default="false"),
        sa.Column("diversity_mode", sa.String(30), server_default="balanced"),
        sa.Column("chunk_priority_strategy", sa.String(30), server_default="relevance"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── context_build_profiles ─────────────────────────
    op.create_table(
        "context_build_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("slug", sa.String(255), nullable=False, unique=True),
        sa.Column("description", sa.Text, server_default=""),
        sa.Column("max_tokens", sa.Integer, server_default="4000"),
        sa.Column("diversity_limit_per_document", sa.Integer, server_default="3"),
        sa.Column("group_by_document", sa.Boolean, server_default="true"),
        sa.Column("preserve_headings", sa.Boolean, server_default="true"),
        sa.Column("include_citations", sa.Boolean, server_default="true"),
        sa.Column("priority_order_json", JSONB, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── agent_knowledge_profiles ───────────────────────
    op.create_table(
        "agent_knowledge_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("slug", sa.String(255), nullable=False, unique=True),
        sa.Column("description", sa.Text, server_default=""),
        sa.Column("allowed_source_ids_json", JSONB, server_default="[]"),
        sa.Column("allowed_source_types_json", JSONB, server_default="[]"),
        sa.Column("retrieval_profile_id", sa.String(36), nullable=True),
        sa.Column("context_build_profile_id", sa.String(36), nullable=True),
        sa.Column("artifacts_access_mode", sa.String(20), server_default="none"),
        sa.Column("can_trigger_reindex", sa.Boolean, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── retrieval_logs ─────────────────────────────────
    op.create_table(
        "retrieval_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), nullable=True, index=True),
        sa.Column("run_id", sa.String(36), nullable=True, index=True),
        sa.Column("step_id", sa.String(36), nullable=True),
        sa.Column("agent_id", sa.String(36), nullable=True),
        sa.Column("query_text", sa.Text, nullable=False),
        sa.Column("retrieval_profile_id", sa.String(36), nullable=True),
        sa.Column("matched_chunk_ids_json", JSONB, server_default="[]"),
        sa.Column("selected_chunk_ids_json", JSONB, server_default="[]"),
        sa.Column("total_candidates", sa.Integer, server_default="0"),
        sa.Column("selected_count", sa.Integer, server_default="0"),
        sa.Column("latency_ms", sa.Integer, server_default="0"),
        sa.Column("estimated_context_tokens", sa.Integer, server_default="0"),
        sa.Column("truncated", sa.Boolean, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), index=True),
    )

    # ── Add knowledge_profile_id to agents ─────────────
    op.add_column("agents", sa.Column("knowledge_profile_id", sa.String(36), nullable=True))
    op.create_index("ix_agents_knowledge_profile_id", "agents", ["knowledge_profile_id"])


def downgrade() -> None:
    op.drop_index("ix_agents_knowledge_profile_id", "agents")
    op.drop_column("agents", "knowledge_profile_id")
    op.drop_table("retrieval_logs")
    op.drop_table("agent_knowledge_profiles")
    op.drop_table("context_build_profiles")
    op.drop_table("retrieval_profiles")
    op.drop_table("ingestion_jobs")
    op.drop_table("knowledge_embeddings")
    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_documents")
    op.drop_table("knowledge_sources")
