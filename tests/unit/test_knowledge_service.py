"""Tests for semantic knowledge retrieval."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from libs.domain.db.models import (
    IngestionJobModel,
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
    KnowledgeEmbeddingModel,
    KnowledgeSourceModel,
)
from libs.knowledge.service import KnowledgeService, _build_embedding_vector


@pytest.mark.asyncio
async def test_run_ingestion_job_creates_embeddings(db_session, tmp_path):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "architecture.md").write_text(
        "Agent orchestrator architecture uses scheduler and worker execution.",
        encoding="utf-8",
    )

    source = KnowledgeSourceModel(
        id=str(uuid.uuid4()),
        name="Docs",
        slug="docs",
        type="local_directory",
        workspace_id="ws-1",
        root_path=str(docs_dir),
        source_uri=str(docs_dir),
        status="valid",
        sync_mode="manual",
        include_patterns=[],
        exclude_patterns=[],
        file_type_allowlist=[],
        max_file_size_bytes=1024 * 1024,
        allow_hidden_files=False,
        is_enabled=True,
    )
    job = IngestionJobModel(
        id=str(uuid.uuid4()),
        source_id=source.id,
        workspace_id=source.workspace_id,
        job_type="full_index",
        status="pending",
    )
    db_session.add(source)
    db_session.add(job)
    await db_session.commit()

    service = KnowledgeService(db_session)
    result = await service.run_ingestion_job(job.id)

    assert result is not None
    assert result.embeddings_created >= 1

    chunks = list((await db_session.execute(select(KnowledgeChunkModel))).scalars().all())
    embeddings = list((await db_session.execute(select(KnowledgeEmbeddingModel))).scalars().all())
    assert len(chunks) >= 1
    assert len(embeddings) == len(chunks)
    assert all(chunk.embedding_status == "completed" for chunk in chunks)


@pytest.mark.asyncio
async def test_retrieve_prefers_semantic_match_with_embeddings(db_session):
    source_id = str(uuid.uuid4())
    document_a = KnowledgeDocumentModel(
        id=str(uuid.uuid4()),
        source_id=source_id,
        workspace_id="ws-1",
        path="/tmp/a.md",
        relative_path="a.md",
        name="a.md",
        extension=".md",
        mime_type="text/markdown",
        checksum="a",
        size_bytes=10,
        status="indexed",
        title="A",
        raw_text_length=10,
        normalized_text_length=10,
    )
    document_b = KnowledgeDocumentModel(
        id=str(uuid.uuid4()),
        source_id=source_id,
        workspace_id="ws-1",
        path="/tmp/b.md",
        relative_path="b.md",
        name="b.md",
        extension=".md",
        mime_type="text/markdown",
        checksum="b",
        size_bytes=10,
        status="indexed",
        title="B",
        raw_text_length=10,
        normalized_text_length=10,
    )
    chunk_a = KnowledgeChunkModel(
        id=str(uuid.uuid4()),
        document_id=document_a.id,
        source_id=source_id,
        workspace_id="ws-1",
        chunk_index=0,
        content="Agent orchestrator architecture uses scheduler and worker queues.",
        token_count=9,
        char_count=68,
        embedding_status="completed",
    )
    chunk_b = KnowledgeChunkModel(
        id=str(uuid.uuid4()),
        document_id=document_b.id,
        source_id=source_id,
        workspace_id="ws-1",
        chunk_index=0,
        content="Project orchestration checklist for release launch and status review.",
        token_count=9,
        char_count=69,
        embedding_status="completed",
    )

    embedding_a = KnowledgeEmbeddingModel(
        id=str(uuid.uuid4()),
        chunk_id=chunk_a.id,
        embedding_model="local-hash-v1",
        vector_dimensions=96,
        embedding_vector=_build_embedding_vector(chunk_a.content),
    )
    embedding_b = KnowledgeEmbeddingModel(
        id=str(uuid.uuid4()),
        chunk_id=chunk_b.id,
        embedding_model="local-hash-v1",
        vector_dimensions=96,
        embedding_vector=_build_embedding_vector(chunk_b.content),
    )
    db_session.add(document_a)
    db_session.add(document_b)
    db_session.add(chunk_a)
    db_session.add(chunk_b)
    db_session.add(embedding_a)
    db_session.add(embedding_b)
    await db_session.commit()

    service = KnowledgeService(db_session)
    result = await service.retrieve(query_text="orchestration architecture", workspace_id="ws-1", top_k=1)

    assert result["selected_count"] == 1
    assert result["chunks"][0]["id"] == chunk_a.id
