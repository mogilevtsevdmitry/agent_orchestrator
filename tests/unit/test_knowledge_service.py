"""Tests for semantic knowledge retrieval."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from libs.domain.db.models import (
    AgentKnowledgeProfileModel,
    ContextBuildProfileModel,
    IngestionJobModel,
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
    KnowledgeEmbeddingModel,
    KnowledgeSourceModel,
    RetrievalProfileModel,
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


@pytest.mark.asyncio
async def test_retrieve_applies_profile_source_restrictions_and_context_budget(db_session):
    source_a = KnowledgeSourceModel(
        id=str(uuid.uuid4()),
        name="Architecture",
        slug="architecture",
        type="local_directory",
        workspace_id="ws-1",
        root_path="/tmp/a",
        source_uri="/tmp/a",
        status="indexed",
    )
    source_b = KnowledgeSourceModel(
        id=str(uuid.uuid4()),
        name="Other",
        slug="other",
        type="web_source",
        workspace_id="ws-1",
        root_path="/tmp/b",
        source_uri="/tmp/b",
        status="indexed",
    )
    profile = RetrievalProfileModel(
        id=str(uuid.uuid4()),
        name="Tight Profile",
        slug="tight-profile",
        search_mode="semantic",
        top_k=5,
        max_context_tokens=10,
        source_scope_mode="selected",
        allowed_source_ids_json=[source_a.id],
    )
    agent_profile = AgentKnowledgeProfileModel(
        id=str(uuid.uuid4()),
        name="Architect",
        slug="architect",
        retrieval_profile_id=profile.id,
        allowed_source_types_json=["local_directory"],
    )
    document_a = KnowledgeDocumentModel(
        id=str(uuid.uuid4()),
        source_id=source_a.id,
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
        source_id=source_b.id,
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
    chunk_a1 = KnowledgeChunkModel(
        id=str(uuid.uuid4()),
        document_id=document_a.id,
        source_id=source_a.id,
        workspace_id="ws-1",
        chunk_index=0,
        content="Architecture worker scheduler design",
        token_count=6,
        char_count=36,
        embedding_status="completed",
    )
    chunk_a2 = KnowledgeChunkModel(
        id=str(uuid.uuid4()),
        document_id=document_a.id,
        source_id=source_a.id,
        workspace_id="ws-1",
        chunk_index=1,
        content="Architecture API planner runtime",
        token_count=6,
        char_count=32,
        embedding_status="completed",
    )
    chunk_b = KnowledgeChunkModel(
        id=str(uuid.uuid4()),
        document_id=document_b.id,
        source_id=source_b.id,
        workspace_id="ws-1",
        chunk_index=0,
        content="Gardening notes and plants",
        token_count=4,
        char_count=25,
        embedding_status="completed",
    )
    embeddings = [
        KnowledgeEmbeddingModel(
            id=str(uuid.uuid4()),
            chunk_id=chunk.id,
            embedding_model="local-hash-v1",
            vector_dimensions=96,
            embedding_vector=_build_embedding_vector(chunk.content),
        )
        for chunk in (chunk_a1, chunk_a2, chunk_b)
    ]
    db_session.add_all(
        [
            source_a,
            source_b,
            profile,
            agent_profile,
            document_a,
            document_b,
            chunk_a1,
            chunk_a2,
            chunk_b,
            *embeddings,
        ]
    )
    await db_session.commit()

    service = KnowledgeService(db_session)
    result = await service.retrieve(
        query_text="architecture runtime scheduler",
        workspace_id="ws-1",
        top_k=5,
        retrieval_profile_id=profile.id,
        knowledge_profile_id=agent_profile.id,
    )

    assert result["selected_count"] == 1
    assert result["chunks"][0]["source_id"] == source_a.id
    assert result["retrieval_profile_id"] == profile.id
    assert result["knowledge_profile_id"] == agent_profile.id
    assert result["estimated_context_tokens"] == 6
    assert result["truncated"] is True


@pytest.mark.asyncio
async def test_build_context_uses_context_profile_and_citations(db_session):
    source = KnowledgeSourceModel(
        id=str(uuid.uuid4()),
        name="Architecture",
        slug="architecture",
        type="local_directory",
        workspace_id="ws-1",
        root_path="/tmp/a",
        source_uri="/tmp/a",
        status="indexed",
    )
    retrieval_profile = RetrievalProfileModel(
        id=str(uuid.uuid4()),
        name="Context Retrieval",
        slug="context-retrieval",
        top_k=5,
        max_context_tokens=20,
        source_scope_mode="selected",
        allowed_source_ids_json=[source.id],
    )
    context_profile = ContextBuildProfileModel(
        id=str(uuid.uuid4()),
        name="Architect Context",
        slug="architect-context",
        max_tokens=10,
        diversity_limit_per_document=1,
        group_by_document=True,
        preserve_headings=True,
        include_citations=True,
        priority_order_json=["relevance"],
    )
    agent_profile = AgentKnowledgeProfileModel(
        id=str(uuid.uuid4()),
        name="Architect",
        slug="architect",
        retrieval_profile_id=retrieval_profile.id,
        context_build_profile_id=context_profile.id,
        allowed_source_ids_json=[source.id],
    )
    document = KnowledgeDocumentModel(
        id=str(uuid.uuid4()),
        source_id=source.id,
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
    chunks = [
        KnowledgeChunkModel(
            id=str(uuid.uuid4()),
            document_id=document.id,
            source_id=source.id,
            workspace_id="ws-1",
            chunk_index=idx,
            content=content,
            token_count=5,
            char_count=len(content),
            heading_context="Architecture > Runtime",
            embedding_status="completed",
        )
        for idx, content in enumerate(
            [
                "Scheduler coordinates worker execution.",
                "Planner produces a decomposed delivery plan.",
            ]
        )
    ]
    embeddings = [
        KnowledgeEmbeddingModel(
            id=str(uuid.uuid4()),
            chunk_id=chunk.id,
            embedding_model="local-hash-v1",
            vector_dimensions=96,
            embedding_vector=_build_embedding_vector(chunk.content),
        )
        for chunk in chunks
    ]
    db_session.add_all([source, retrieval_profile, context_profile, agent_profile, document, *chunks, *embeddings])
    await db_session.commit()

    service = KnowledgeService(db_session)
    result = await service.build_context(
        query_text="scheduler worker planner",
        workspace_id="ws-1",
        knowledge_profile_id=agent_profile.id,
    )

    assert result["context_build_profile_id"] == context_profile.id
    assert result["retrieval_profile_id"] == retrieval_profile.id
    assert len(result["selected_chunk_ids"]) == 1
    assert source.id in result["context_text"]
    assert "Architecture > Runtime" in result["context_text"]
    assert result["truncated"] is True
