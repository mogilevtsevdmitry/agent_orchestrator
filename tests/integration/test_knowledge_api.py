"""Integration tests for Stage 3 — Knowledge Layer API."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import (
    AgentKnowledgeProfileModel,
    ContextBuildProfileModel,
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
    KnowledgeSourceModel,
    IngestionJobModel,
    RetrievalLogModel,
    RetrievalProfileModel,
)


async def _seed_source(db: AsyncSession, **overrides) -> KnowledgeSourceModel:
    defaults = dict(
        id=str(uuid.uuid4()),
        name="Test Source",
        slug=f"test-source-{uuid.uuid4().hex[:6]}",
        type="local_directory",
        status="draft",
        root_path="/tmp/docs",
    )
    defaults.update(overrides)
    src = KnowledgeSourceModel(**defaults)
    db.add(src)
    await db.commit()
    return src


def _override_db(db_session):
    from apps.api.dependencies import get_db
    from apps.api.main import app

    async def override():
        yield db_session

    app.dependency_overrides[get_db] = override


# ── Knowledge Sources CRUD ────────────────────────────


@pytest.mark.asyncio
class TestKnowledgeSources:

    async def test_create_source(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        resp = await api_client.post("/api/v1/knowledge/sources", json={
            "name": "My Docs",
            "type": "local_directory",
            "root_path": "/workspace/docs",
            "description": "Test docs source",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "My Docs"
        assert data["type"] == "local_directory"
        assert data["slug"] == "my-docs"
        assert data["status"] == "draft"
        assert data["is_enabled"] is True

    async def test_list_sources(self, api_client: AsyncClient, db_session: AsyncSession):
        await _seed_source(db_session, name="Source A")
        await _seed_source(db_session, name="Source B")
        _override_db(db_session)

        resp = await api_client.get("/api/v1/knowledge/sources")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 2

    async def test_get_source(self, api_client: AsyncClient, db_session: AsyncSession):
        src = await _seed_source(db_session, name="Detail Source")
        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/knowledge/sources/{src.id}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "Detail Source"

    async def test_get_source_404(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        resp = await api_client.get(f"/api/v1/knowledge/sources/{uuid.uuid4()}")
        assert resp.status_code == 404

    async def test_update_source(self, api_client: AsyncClient, db_session: AsyncSession):
        src = await _seed_source(db_session, name="Old Name")
        _override_db(db_session)

        resp = await api_client.patch(
            f"/api/v1/knowledge/sources/{src.id}",
            json={"name": "New Name", "description": "Updated desc"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "New Name"
        assert data["description"] == "Updated desc"
        assert data["slug"] == "new-name"

    async def test_enable_disable_source(self, api_client: AsyncClient, db_session: AsyncSession):
        src = await _seed_source(db_session)
        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/knowledge/sources/{src.id}/disable")
        assert resp.status_code == 200
        assert resp.json()["is_enabled"] is False

        resp = await api_client.post(f"/api/v1/knowledge/sources/{src.id}/enable")
        assert resp.status_code == 200
        assert resp.json()["is_enabled"] is True

    async def test_filter_by_workspace(self, api_client: AsyncClient, db_session: AsyncSession):
        ws_id = str(uuid.uuid4())
        await _seed_source(db_session, name="WS Source", workspace_id=ws_id)
        await _seed_source(db_session, name="Other Source", workspace_id=str(uuid.uuid4()))
        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/knowledge/sources?workspace_id={ws_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "WS Source"


# ── Documents & Chunks ────────────────────────────────


@pytest.mark.asyncio
class TestDocumentsAndChunks:

    async def test_list_documents(self, api_client: AsyncClient, db_session: AsyncSession):
        src = await _seed_source(db_session)
        doc = KnowledgeDocumentModel(
            id=str(uuid.uuid4()),
            source_id=src.id,
            path="/tmp/docs/readme.md",
            name="readme.md",
            extension=".md",
            status="indexed",
        )
        db_session.add(doc)
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/knowledge/sources/{src.id}/documents")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "readme.md"

    async def test_list_documents_source_404(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        resp = await api_client.get(f"/api/v1/knowledge/sources/{uuid.uuid4()}/documents")
        assert resp.status_code == 404

    async def test_list_chunks(self, api_client: AsyncClient, db_session: AsyncSession):
        src = await _seed_source(db_session)
        doc_id = str(uuid.uuid4())
        db_session.add(KnowledgeDocumentModel(
            id=doc_id, source_id=src.id, path="/tmp/docs/file.md",
        ))
        db_session.add(KnowledgeChunkModel(
            id=str(uuid.uuid4()), document_id=doc_id, source_id=src.id,
            chunk_index=0, content="First chunk of text",
            token_count=5, char_count=20,
        ))
        db_session.add(KnowledgeChunkModel(
            id=str(uuid.uuid4()), document_id=doc_id, source_id=src.id,
            chunk_index=1, content="Second chunk of text",
            token_count=5, char_count=21,
        ))
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/knowledge/documents/{doc_id}/chunks")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["chunk_index"] == 0
        assert data[1]["chunk_index"] == 1


# ── Ingestion Jobs ────────────────────────────────────


@pytest.mark.asyncio
class TestIngestionJobs:

    async def test_trigger_index(self, api_client: AsyncClient, db_session: AsyncSession):
        src = await _seed_source(db_session)
        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/knowledge/sources/{src.id}/index?job_type=full_index")
        assert resp.status_code == 201
        data = resp.json()
        assert data["source_id"] == src.id
        assert data["job_type"] == "full_index"
        assert data["status"] == "pending"

    async def test_list_jobs(self, api_client: AsyncClient, db_session: AsyncSession):
        src = await _seed_source(db_session)
        db_session.add(IngestionJobModel(
            id=str(uuid.uuid4()), source_id=src.id,
            job_type="full_index", status="completed",
        ))
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/knowledge/jobs?source_id={src.id}")
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    async def test_get_job(self, api_client: AsyncClient, db_session: AsyncSession):
        src = await _seed_source(db_session)
        job_id = str(uuid.uuid4())
        db_session.add(IngestionJobModel(
            id=job_id, source_id=src.id,
            job_type="scan_only", status="running",
        ))
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/knowledge/jobs/{job_id}")
        assert resp.status_code == 200
        assert resp.json()["job_type"] == "scan_only"

    async def test_get_job_404(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        resp = await api_client.get(f"/api/v1/knowledge/jobs/{uuid.uuid4()}")
        assert resp.status_code == 404

    async def test_run_job_indexes_local_directory(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        tmp_path: Path,
    ):
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir(parents=True, exist_ok=True)
        (docs_dir / "architecture.md").write_text(
            "Agent orchestrator architecture includes scheduler and worker.",
            encoding="utf-8",
        )

        src = await _seed_source(
            db_session,
            type="local_directory",
            root_path=str(docs_dir),
            status="valid",
        )
        _override_db(db_session)

        create_job = await api_client.post(f"/api/v1/knowledge/sources/{src.id}/index?job_type=full_index")
        assert create_job.status_code == 201
        job_id = create_job.json()["id"]

        run_job = await api_client.post(f"/api/v1/knowledge/jobs/{job_id}/run")
        assert run_job.status_code == 200
        data = run_job.json()
        assert data["status"] in ("completed", "partial_failure")
        assert data["documents_processed"] >= 1
        assert data["chunks_created"] >= 1

        docs = await api_client.get(f"/api/v1/knowledge/sources/{src.id}/documents")
        assert docs.status_code == 200
        assert len(docs.json()) >= 1


# ── Retrieval Profiles ────────────────────────────────


@pytest.mark.asyncio
class TestRetrievalProfiles:

    async def test_create_profile(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        resp = await api_client.post("/api/v1/knowledge/retrieval-profiles", json={
            "name": "Fast Lookup",
            "search_mode": "semantic",
            "top_k": 5,
            "max_context_tokens": 2000,
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Fast Lookup"
        assert data["slug"] == "fast-lookup"
        assert data["top_k"] == 5

    async def test_list_profiles(self, api_client: AsyncClient, db_session: AsyncSession):
        db_session.add(RetrievalProfileModel(
            id=str(uuid.uuid4()), name="Profile A",
            slug=f"profile-a-{uuid.uuid4().hex[:6]}",
        ))
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.get("/api/v1/knowledge/retrieval-profiles")
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    async def test_update_profile(self, api_client: AsyncClient, db_session: AsyncSession):
        profile_id = str(uuid.uuid4())
        db_session.add(RetrievalProfileModel(
            id=profile_id, name="Old Profile",
            slug=f"old-profile-{uuid.uuid4().hex[:6]}",
        ))
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.patch(
            f"/api/v1/knowledge/retrieval-profiles/{profile_id}",
            json={"name": "New Profile", "top_k": 20},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "New Profile"
        assert data["top_k"] == 20

    async def test_get_profile_404(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        resp = await api_client.get(f"/api/v1/knowledge/retrieval-profiles/{uuid.uuid4()}")
        assert resp.status_code == 404


@pytest.mark.asyncio
class TestAgentKnowledgeProfiles:

    async def test_create_and_update_agent_profile(self, api_client: AsyncClient, db_session: AsyncSession):
        retrieval_profile = RetrievalProfileModel(
            id=str(uuid.uuid4()),
            name="Project Retrieval",
            slug=f"project-retrieval-{uuid.uuid4().hex[:6]}",
            top_k=4,
        )
        db_session.add(retrieval_profile)
        await db_session.commit()
        _override_db(db_session)

        create_resp = await api_client.post(
            "/api/v1/knowledge/agent-profiles",
            json={
                "name": "Architect Profile",
                "allowed_source_ids_json": ["src-1"],
                "allowed_source_types_json": ["local_directory"],
                "retrieval_profile_id": retrieval_profile.id,
                "artifacts_access_mode": "read_only",
            },
        )
        assert create_resp.status_code == 201
        profile = create_resp.json()
        assert profile["name"] == "Architect Profile"
        assert profile["slug"] == "architect-profile"
        assert profile["retrieval_profile_id"] == retrieval_profile.id

        patch_resp = await api_client.patch(
            f"/api/v1/knowledge/agent-profiles/{profile['id']}",
            json={"can_trigger_reindex": True, "description": "Project-level access"},
        )
        assert patch_resp.status_code == 200
        patched = patch_resp.json()
        assert patched["can_trigger_reindex"] is True
        assert patched["description"] == "Project-level access"

        list_resp = await api_client.get("/api/v1/knowledge/agent-profiles")
        assert list_resp.status_code == 200
        assert any(item["id"] == profile["id"] for item in list_resp.json())

    async def test_get_agent_profile_404(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        resp = await api_client.get(f"/api/v1/knowledge/agent-profiles/{uuid.uuid4()}")
        assert resp.status_code == 404


@pytest.mark.asyncio
class TestContextBuildProfiles:

    async def test_create_and_update_context_profile(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)

        create_resp = await api_client.post(
            "/api/v1/knowledge/context-build-profiles",
            json={
                "name": "Architect Context",
                "max_tokens": 3000,
                "diversity_limit_per_document": 2,
                "include_citations": True,
            },
        )
        assert create_resp.status_code == 201
        profile = create_resp.json()
        assert profile["name"] == "Architect Context"
        assert profile["slug"] == "architect-context"

        patch_resp = await api_client.patch(
            f"/api/v1/knowledge/context-build-profiles/{profile['id']}",
            json={"max_tokens": 1200, "group_by_document": False},
        )
        assert patch_resp.status_code == 200
        patched = patch_resp.json()
        assert patched["max_tokens"] == 1200
        assert patched["group_by_document"] is False

        list_resp = await api_client.get("/api/v1/knowledge/context-build-profiles")
        assert list_resp.status_code == 200
        assert any(item["id"] == profile["id"] for item in list_resp.json())


# ── Retrieval Logs ────────────────────────────────────


@pytest.mark.asyncio
class TestRetrievalLogs:

    async def test_list_retrieval_logs(self, api_client: AsyncClient, db_session: AsyncSession):
        ws_id = str(uuid.uuid4())
        db_session.add(RetrievalLogModel(
            id=str(uuid.uuid4()), workspace_id=ws_id,
            query_text="What is the architecture?",
            total_candidates=15, selected_count=5,
            latency_ms=120,
        ))
        db_session.add(RetrievalLogModel(
            id=str(uuid.uuid4()), workspace_id=str(uuid.uuid4()),
            query_text="Other query",
        ))
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/knowledge/retrieval-logs?workspace_id={ws_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["query_text"] == "What is the architecture?"
        assert data[0]["latency_ms"] == 120

    async def test_get_retrieval_log(self, api_client: AsyncClient, db_session: AsyncSession):
        log_id = str(uuid.uuid4())
        db_session.add(RetrievalLogModel(
            id=log_id, query_text="Find relevant docs",
            selected_count=3,
        ))
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/knowledge/retrieval-logs/{log_id}")
        assert resp.status_code == 200
        assert resp.json()["selected_count"] == 3

    async def test_get_retrieval_log_404(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        resp = await api_client.get(f"/api/v1/knowledge/retrieval-logs/{uuid.uuid4()}")
        assert resp.status_code == 404


@pytest.mark.asyncio
class TestRetrievalRuntime:

    async def test_retrieve_returns_ranked_chunks(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        tmp_path: Path,
    ):
        docs_dir = tmp_path / "retrieval_docs"
        docs_dir.mkdir(parents=True, exist_ok=True)
        (docs_dir / "system.md").write_text(
            "The orchestrator uses a scheduler, worker, and API layer.",
            encoding="utf-8",
        )
        (docs_dir / "notes.md").write_text(
            "Unrelated note about gardening and plants.",
            encoding="utf-8",
        )

        src = await _seed_source(
            db_session,
            type="local_directory",
            root_path=str(docs_dir),
            status="valid",
        )
        _override_db(db_session)

        trigger = await api_client.post(
            f"/api/v1/knowledge/sources/{src.id}/index?job_type=full_index&run_now=true"
        )
        assert trigger.status_code == 201
        assert trigger.json()["documents_processed"] >= 1

        retrieve = await api_client.post(
            "/api/v1/knowledge/retrieve",
            json={
                "query_text": "scheduler worker api",
                "top_k": 3,
                "source_ids": [src.id],
            },
        )
        assert retrieve.status_code == 200
        data = retrieve.json()
        assert data["selected_count"] >= 1
        assert any("scheduler" in chunk["content"].lower() for chunk in data["chunks"])

        logs = await api_client.get("/api/v1/knowledge/retrieval-logs")
        assert logs.status_code == 200
        assert len(logs.json()) >= 1

    async def test_managed_retrieve_uses_profiles(self, api_client: AsyncClient, db_session: AsyncSession):
        source = await _seed_source(
            db_session,
            type="local_directory",
            workspace_id="ws-1",
            status="indexed",
        )
        other_source = await _seed_source(
            db_session,
            type="web_source",
            workspace_id="ws-1",
            status="indexed",
            name="Web Notes",
            slug=f"web-notes-{uuid.uuid4().hex[:6]}",
        )
        retrieval_profile = RetrievalProfileModel(
            id=str(uuid.uuid4()),
            name="Bounded Retrieval",
            slug=f"bounded-retrieval-{uuid.uuid4().hex[:6]}",
            top_k=5,
            max_context_tokens=8,
            source_scope_mode="selected",
            allowed_source_ids_json=[source.id],
        )
        agent_profile = AgentKnowledgeProfileModel(
            id=str(uuid.uuid4()),
            name="Delivery Architect",
            slug=f"delivery-architect-{uuid.uuid4().hex[:6]}",
            retrieval_profile_id=retrieval_profile.id,
            allowed_source_types_json=["local_directory"],
        )
        db_session.add(retrieval_profile)
        db_session.add(agent_profile)

        doc_a = KnowledgeDocumentModel(
            id=str(uuid.uuid4()),
            source_id=source.id,
            workspace_id="ws-1",
            path="/tmp/a.md",
            name="a.md",
            extension=".md",
            status="indexed",
        )
        doc_b = KnowledgeDocumentModel(
            id=str(uuid.uuid4()),
            source_id=other_source.id,
            workspace_id="ws-1",
            path="/tmp/b.md",
            name="b.md",
            extension=".md",
            status="indexed",
        )
        chunk_a = KnowledgeChunkModel(
            id=str(uuid.uuid4()),
            document_id=doc_a.id,
            source_id=source.id,
            workspace_id="ws-1",
            chunk_index=0,
            content="Scheduler worker orchestration",
            token_count=5,
            char_count=30,
            embedding_status="completed",
        )
        chunk_b = KnowledgeChunkModel(
            id=str(uuid.uuid4()),
            document_id=doc_b.id,
            source_id=other_source.id,
            workspace_id="ws-1",
            chunk_index=0,
            content="Gardening flowers plants",
            token_count=4,
            char_count=24,
            embedding_status="completed",
        )
        db_session.add_all([doc_a, doc_b, chunk_a, chunk_b])
        await db_session.commit()
        _override_db(db_session)

        retrieve = await api_client.post(
            "/api/v1/knowledge/retrieve-managed",
            json={
                "query_text": "scheduler worker orchestration",
                "workspace_id": "ws-1",
                "retrieval_profile_id": retrieval_profile.id,
                "knowledge_profile_id": agent_profile.id,
            },
        )
        assert retrieve.status_code == 200
        data = retrieve.json()
        assert data["selected_count"] == 1
        assert data["retrieval_profile_id"] == retrieval_profile.id
        assert data["knowledge_profile_id"] == agent_profile.id
        assert data["chunks"][0]["source_id"] == source.id

    async def test_build_context_uses_context_profile(self, api_client: AsyncClient, db_session: AsyncSession):
        source = await _seed_source(
            db_session,
            type="local_directory",
            workspace_id="ws-1",
            status="indexed",
        )
        retrieval_profile = RetrievalProfileModel(
            id=str(uuid.uuid4()),
            name="Context Retrieval",
            slug=f"context-retrieval-{uuid.uuid4().hex[:6]}",
            top_k=5,
            max_context_tokens=20,
            source_scope_mode="selected",
            allowed_source_ids_json=[source.id],
        )
        context_profile = ContextBuildProfileModel(
            id=str(uuid.uuid4()),
            name="Architect Context",
            slug=f"architect-context-{uuid.uuid4().hex[:6]}",
            max_tokens=10,
            diversity_limit_per_document=1,
            include_citations=True,
            group_by_document=True,
        )
        agent_profile = AgentKnowledgeProfileModel(
            id=str(uuid.uuid4()),
            name="Architect",
            slug=f"architect-{uuid.uuid4().hex[:6]}",
            retrieval_profile_id=retrieval_profile.id,
            context_build_profile_id=context_profile.id,
            allowed_source_ids_json=[source.id],
        )
        document = KnowledgeDocumentModel(
            id=str(uuid.uuid4()),
            source_id=source.id,
            workspace_id="ws-1",
            path="/tmp/context.md",
            name="context.md",
            extension=".md",
            status="indexed",
        )
        chunks = [
            KnowledgeChunkModel(
                id=str(uuid.uuid4()),
                document_id=document.id,
                source_id=source.id,
                workspace_id="ws-1",
                chunk_index=index,
                content=content,
                token_count=5,
                char_count=len(content),
                heading_context="Architecture > Runtime",
                embedding_status="completed",
            )
            for index, content in enumerate(
                [
                    "Scheduler coordinates worker execution",
                    "Planner decomposes work items",
                ]
            )
        ]
        db_session.add_all([retrieval_profile, context_profile, agent_profile, document, *chunks])
        await db_session.commit()
        _override_db(db_session)

        resp = await api_client.post(
            "/api/v1/knowledge/build-context",
            json={
                "query_text": "scheduler planner execution",
                "workspace_id": "ws-1",
                "knowledge_profile_id": agent_profile.id,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["context_build_profile_id"] == context_profile.id
        assert len(data["selected_chunk_ids"]) == 1
        assert "Architecture > Runtime" in data["context_text"]
        assert source.id in data["context_text"]
