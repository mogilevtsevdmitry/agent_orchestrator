"""Knowledge layer API router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db
from apps.api.schemas.knowledge_profiles import (
    AgentKnowledgeProfileResponse,
    BuildKnowledgeContextRequest,
    BuildKnowledgeContextResponse,
    ContextBuildProfileResponse,
    CreateAgentKnowledgeProfileRequest,
    CreateContextBuildProfileRequest,
    ManagedKnowledgeRetrieveRequest,
    ManagedKnowledgeRetrieveResponse,
    UpdateAgentKnowledgeProfileRequest,
    UpdateContextBuildProfileRequest,
)
from apps.api.schemas.requests import (
    CreateKnowledgeSourceRequest,
    CreateRetrievalProfileRequest,
    KnowledgeRetrieveRequest,
    UpdateKnowledgeSourceRequest,
    UpdateRetrievalProfileRequest,
)
from apps.api.schemas.responses import (
    IngestionJobResponse,
    KnowledgeRetrieveResponse,
    KnowledgeChunkResponse,
    KnowledgeDocumentResponse,
    KnowledgeSourceResponse,
    RetrievalLogResponse,
    RetrievalProfileResponse,
)
from libs.knowledge.service import KnowledgeService

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])


# ── Mapping helpers ──────────────────────────────────────────────────────────


def _source_to_response(s) -> KnowledgeSourceResponse:
    return KnowledgeSourceResponse(
        id=s.id,
        workspace_id=s.workspace_id,
        name=s.name,
        slug=s.slug,
        type=s.type,
        status=s.status,
        source_uri=s.source_uri,
        root_path=s.root_path,
        description=s.description,
        sync_mode=s.sync_mode,
        include_patterns=s.include_patterns if s.include_patterns else [],
        exclude_patterns=s.exclude_patterns if s.exclude_patterns else [],
        file_type_allowlist=s.file_type_allowlist if s.file_type_allowlist else [],
        max_file_size_bytes=s.max_file_size_bytes,
        allow_hidden_files=s.allow_hidden_files,
        is_enabled=s.is_enabled,
        last_scanned_at=s.last_scanned_at,
        last_indexed_at=s.last_indexed_at,
        last_error=s.last_error,
        documents_count=s.documents_count,
        chunks_count=s.chunks_count,
        created_at=s.created_at,
        updated_at=s.updated_at,
    )


def _document_to_response(d) -> KnowledgeDocumentResponse:
    return KnowledgeDocumentResponse(
        id=d.id,
        source_id=d.source_id,
        workspace_id=d.workspace_id,
        path=d.path,
        relative_path=d.relative_path,
        name=d.name,
        extension=d.extension,
        mime_type=d.mime_type,
        checksum=d.checksum,
        size_bytes=d.size_bytes,
        status=d.status,
        title=d.title,
        raw_text_length=d.raw_text_length,
        normalized_text_length=d.normalized_text_length,
        section_count=d.section_count,
        chunks_count=d.chunks_count,
        last_seen_at=d.last_seen_at,
        last_indexed_at=d.last_indexed_at,
        created_at=d.created_at,
        updated_at=d.updated_at,
    )


def _chunk_to_response(c) -> KnowledgeChunkResponse:
    return KnowledgeChunkResponse(
        id=c.id,
        document_id=c.document_id,
        source_id=c.source_id,
        workspace_id=c.workspace_id,
        chunk_index=c.chunk_index,
        content=c.content,
        token_count=c.token_count,
        char_count=c.char_count,
        section_path=c.section_path,
        heading_context=c.heading_context,
        language=c.language,
        metadata_json=c.metadata_json if c.metadata_json else {},
        embedding_status=c.embedding_status,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _job_to_response(j) -> IngestionJobResponse:
    return IngestionJobResponse(
        id=j.id,
        workspace_id=j.workspace_id,
        source_id=j.source_id,
        job_type=j.job_type,
        status=j.status,
        documents_discovered=j.documents_discovered,
        documents_processed=j.documents_processed,
        documents_failed=j.documents_failed,
        chunks_created=j.chunks_created,
        chunks_updated=j.chunks_updated,
        embeddings_created=j.embeddings_created,
        error_summary=j.error_summary,
        triggered_by=j.triggered_by,
        started_at=j.started_at,
        finished_at=j.finished_at,
        created_at=j.created_at,
    )


def _retrieval_profile_to_response(p) -> RetrievalProfileResponse:
    return RetrievalProfileResponse(
        id=p.id,
        name=p.name,
        slug=p.slug,
        description=p.description,
        search_mode=p.search_mode,
        top_k=p.top_k,
        max_context_tokens=p.max_context_tokens,
        source_scope_mode=p.source_scope_mode,
        allowed_source_ids_json=p.allowed_source_ids_json if p.allowed_source_ids_json else [],
        reranking_enabled=p.reranking_enabled,
        diversity_mode=p.diversity_mode,
        chunk_priority_strategy=p.chunk_priority_strategy,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


def _retrieval_log_to_response(log) -> RetrievalLogResponse:
    return RetrievalLogResponse(
        id=log.id,
        workspace_id=log.workspace_id,
        run_id=log.run_id,
        step_id=log.step_id,
        agent_id=log.agent_id,
        query_text=log.query_text,
        retrieval_profile_id=log.retrieval_profile_id,
        matched_chunk_ids_json=log.matched_chunk_ids_json if log.matched_chunk_ids_json else [],
        selected_chunk_ids_json=log.selected_chunk_ids_json if log.selected_chunk_ids_json else [],
        total_candidates=log.total_candidates,
        selected_count=log.selected_count,
        latency_ms=log.latency_ms,
        estimated_context_tokens=log.estimated_context_tokens,
        truncated=log.truncated,
        created_at=log.created_at,
    )


def _agent_knowledge_profile_to_response(profile) -> AgentKnowledgeProfileResponse:
    return AgentKnowledgeProfileResponse(
        id=profile.id,
        name=profile.name,
        slug=profile.slug,
        description=profile.description,
        allowed_source_ids_json=profile.allowed_source_ids_json if profile.allowed_source_ids_json else [],
        allowed_source_types_json=(
            profile.allowed_source_types_json if profile.allowed_source_types_json else []
        ),
        retrieval_profile_id=profile.retrieval_profile_id,
        context_build_profile_id=profile.context_build_profile_id,
        artifacts_access_mode=profile.artifacts_access_mode,
        can_trigger_reindex=profile.can_trigger_reindex,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def _context_build_profile_to_response(profile) -> ContextBuildProfileResponse:
    return ContextBuildProfileResponse(
        id=profile.id,
        name=profile.name,
        slug=profile.slug,
        description=profile.description,
        max_tokens=profile.max_tokens,
        diversity_limit_per_document=profile.diversity_limit_per_document,
        group_by_document=profile.group_by_document,
        preserve_headings=profile.preserve_headings,
        include_citations=profile.include_citations,
        priority_order_json=profile.priority_order_json if profile.priority_order_json else [],
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


# ── Sources ──────────────────────────────────────────────────────────────────


@router.get("/sources", response_model=list[KnowledgeSourceResponse])
async def list_sources(
    workspace_id: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeSourceResponse]:
    svc = KnowledgeService(db)
    sources = await svc.list_sources(workspace_id=workspace_id)
    return [_source_to_response(s) for s in sources]


@router.post("/sources", response_model=KnowledgeSourceResponse, status_code=201)
async def create_source(
    body: CreateKnowledgeSourceRequest,
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    svc = KnowledgeService(db)
    source = await svc.create_source(body.model_dump(exclude_none=True))
    return _source_to_response(source)


@router.get("/sources/{source_id}", response_model=KnowledgeSourceResponse)
async def get_source(
    source_id: str,
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    svc = KnowledgeService(db)
    source = await svc.get_source(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Knowledge source not found")
    return _source_to_response(source)


@router.patch("/sources/{source_id}", response_model=KnowledgeSourceResponse)
async def update_source(
    source_id: str,
    body: UpdateKnowledgeSourceRequest,
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    svc = KnowledgeService(db)
    source = await svc.update_source(source_id, updates)
    if not source:
        raise HTTPException(status_code=404, detail="Knowledge source not found")
    return _source_to_response(source)


@router.post("/sources/{source_id}/enable", response_model=KnowledgeSourceResponse)
async def enable_source(
    source_id: str,
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    svc = KnowledgeService(db)
    source = await svc.enable_source(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Knowledge source not found")
    return _source_to_response(source)


@router.post("/sources/{source_id}/disable", response_model=KnowledgeSourceResponse)
async def disable_source(
    source_id: str,
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceResponse:
    svc = KnowledgeService(db)
    source = await svc.disable_source(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Knowledge source not found")
    return _source_to_response(source)


# ── Documents ────────────────────────────────────────────────────────────────


@router.get("/sources/{source_id}/documents", response_model=list[KnowledgeDocumentResponse])
async def list_documents(
    source_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeDocumentResponse]:
    svc = KnowledgeService(db)
    source = await svc.get_source(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Knowledge source not found")
    documents = await svc.list_documents(source_id=source_id)
    return [_document_to_response(d) for d in documents]


# ── Chunks ───────────────────────────────────────────────────────────────────


@router.get("/documents/{document_id}/chunks", response_model=list[KnowledgeChunkResponse])
async def list_chunks(
    document_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeChunkResponse]:
    svc = KnowledgeService(db)
    document = await svc.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    chunks = await svc.list_chunks(document_id=document_id)
    return [_chunk_to_response(c) for c in chunks]


# ── Ingestion Jobs ───────────────────────────────────────────────────────────


@router.get("/jobs", response_model=list[IngestionJobResponse])
async def list_jobs(
    source_id: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[IngestionJobResponse]:
    svc = KnowledgeService(db)
    jobs = await svc.list_ingestion_jobs(source_id=source_id)
    return [_job_to_response(j) for j in jobs]


@router.post("/sources/{source_id}/index", response_model=IngestionJobResponse, status_code=201)
async def trigger_indexing(
    source_id: str,
    job_type: str = "full_index",
    run_now: bool = False,
    db: AsyncSession = Depends(get_db),
) -> IngestionJobResponse:
    svc = KnowledgeService(db)
    source = await svc.get_source(source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Knowledge source not found")
    job = await svc.create_ingestion_job(source_id=source_id, job_type=job_type)
    if run_now:
        job = await svc.run_ingestion_job(job.id) or job
    return _job_to_response(job)


@router.get("/jobs/{job_id}", response_model=IngestionJobResponse)
async def get_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
) -> IngestionJobResponse:
    svc = KnowledgeService(db)
    job = await svc.get_ingestion_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found")
    return _job_to_response(job)


@router.post("/jobs/{job_id}/run", response_model=IngestionJobResponse)
async def run_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
) -> IngestionJobResponse:
    svc = KnowledgeService(db)
    job = await svc.run_ingestion_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found")
    return _job_to_response(job)


# ── Retrieval Profiles ───────────────────────────────────────────────────────


@router.get("/retrieval-profiles", response_model=list[RetrievalProfileResponse])
async def list_retrieval_profiles(
    db: AsyncSession = Depends(get_db),
) -> list[RetrievalProfileResponse]:
    svc = KnowledgeService(db)
    profiles = await svc.list_retrieval_profiles()
    return [_retrieval_profile_to_response(p) for p in profiles]


@router.post("/retrieval-profiles", response_model=RetrievalProfileResponse, status_code=201)
async def create_retrieval_profile(
    body: CreateRetrievalProfileRequest,
    db: AsyncSession = Depends(get_db),
) -> RetrievalProfileResponse:
    svc = KnowledgeService(db)
    profile = await svc.create_retrieval_profile(body.model_dump(exclude_none=True))
    return _retrieval_profile_to_response(profile)


@router.get("/retrieval-profiles/{profile_id}", response_model=RetrievalProfileResponse)
async def get_retrieval_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db),
) -> RetrievalProfileResponse:
    svc = KnowledgeService(db)
    profile = await svc.get_retrieval_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Retrieval profile not found")
    return _retrieval_profile_to_response(profile)


@router.patch("/retrieval-profiles/{profile_id}", response_model=RetrievalProfileResponse)
async def update_retrieval_profile(
    profile_id: str,
    body: UpdateRetrievalProfileRequest,
    db: AsyncSession = Depends(get_db),
) -> RetrievalProfileResponse:
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    svc = KnowledgeService(db)
    profile = await svc.update_retrieval_profile(profile_id, updates)
    if not profile:
        raise HTTPException(status_code=404, detail="Retrieval profile not found")
    return _retrieval_profile_to_response(profile)


# ── Agent Knowledge Profiles ────────────────────────────────────────────────


@router.get("/agent-profiles", response_model=list[AgentKnowledgeProfileResponse])
async def list_agent_knowledge_profiles(
    db: AsyncSession = Depends(get_db),
) -> list[AgentKnowledgeProfileResponse]:
    svc = KnowledgeService(db)
    profiles = await svc.list_agent_knowledge_profiles()
    return [_agent_knowledge_profile_to_response(profile) for profile in profiles]


@router.post("/agent-profiles", response_model=AgentKnowledgeProfileResponse, status_code=201)
async def create_agent_knowledge_profile(
    body: CreateAgentKnowledgeProfileRequest,
    db: AsyncSession = Depends(get_db),
) -> AgentKnowledgeProfileResponse:
    svc = KnowledgeService(db)
    profile = await svc.create_agent_knowledge_profile(body.model_dump(exclude_none=True))
    return _agent_knowledge_profile_to_response(profile)


@router.get("/agent-profiles/{profile_id}", response_model=AgentKnowledgeProfileResponse)
async def get_agent_knowledge_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db),
) -> AgentKnowledgeProfileResponse:
    svc = KnowledgeService(db)
    profile = await svc.get_agent_knowledge_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Agent knowledge profile not found")
    return _agent_knowledge_profile_to_response(profile)


@router.patch("/agent-profiles/{profile_id}", response_model=AgentKnowledgeProfileResponse)
async def update_agent_knowledge_profile(
    profile_id: str,
    body: UpdateAgentKnowledgeProfileRequest,
    db: AsyncSession = Depends(get_db),
) -> AgentKnowledgeProfileResponse:
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    svc = KnowledgeService(db)
    profile = await svc.update_agent_knowledge_profile(profile_id, updates)
    if not profile:
        raise HTTPException(status_code=404, detail="Agent knowledge profile not found")
    return _agent_knowledge_profile_to_response(profile)


# ── Context Build Profiles ──────────────────────────────────────────────────


@router.get("/context-build-profiles", response_model=list[ContextBuildProfileResponse])
async def list_context_build_profiles(
    db: AsyncSession = Depends(get_db),
) -> list[ContextBuildProfileResponse]:
    svc = KnowledgeService(db)
    profiles = await svc.list_context_build_profiles()
    return [_context_build_profile_to_response(profile) for profile in profiles]


@router.post("/context-build-profiles", response_model=ContextBuildProfileResponse, status_code=201)
async def create_context_build_profile(
    body: CreateContextBuildProfileRequest,
    db: AsyncSession = Depends(get_db),
) -> ContextBuildProfileResponse:
    svc = KnowledgeService(db)
    profile = await svc.create_context_build_profile(body.model_dump(exclude_none=True))
    return _context_build_profile_to_response(profile)


@router.get("/context-build-profiles/{profile_id}", response_model=ContextBuildProfileResponse)
async def get_context_build_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db),
) -> ContextBuildProfileResponse:
    svc = KnowledgeService(db)
    profile = await svc.get_context_build_profile(profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Context build profile not found")
    return _context_build_profile_to_response(profile)


@router.patch("/context-build-profiles/{profile_id}", response_model=ContextBuildProfileResponse)
async def update_context_build_profile(
    profile_id: str,
    body: UpdateContextBuildProfileRequest,
    db: AsyncSession = Depends(get_db),
) -> ContextBuildProfileResponse:
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    svc = KnowledgeService(db)
    profile = await svc.update_context_build_profile(profile_id, updates)
    if not profile:
        raise HTTPException(status_code=404, detail="Context build profile not found")
    return _context_build_profile_to_response(profile)


# ── Retrieval Logs ───────────────────────────────────────────────────────────


@router.get("/retrieval-logs", response_model=list[RetrievalLogResponse])
async def list_retrieval_logs(
    workspace_id: str | None = None,
    run_id: str | None = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
) -> list[RetrievalLogResponse]:
    svc = KnowledgeService(db)
    logs = await svc.list_retrieval_logs(workspace_id=workspace_id, run_id=run_id, limit=limit)
    return [_retrieval_log_to_response(log) for log in logs]


@router.get("/retrieval-logs/{log_id}", response_model=RetrievalLogResponse)
async def get_retrieval_log(
    log_id: str,
    db: AsyncSession = Depends(get_db),
) -> RetrievalLogResponse:
    svc = KnowledgeService(db)
    log = await svc.get_retrieval_log(log_id)
    if not log:
        raise HTTPException(status_code=404, detail="Retrieval log not found")
    return _retrieval_log_to_response(log)


@router.post("/retrieve", response_model=KnowledgeRetrieveResponse)
async def retrieve_context(
    body: KnowledgeRetrieveRequest,
    db: AsyncSession = Depends(get_db),
) -> KnowledgeRetrieveResponse:
    svc = KnowledgeService(db)
    result = await svc.retrieve(
        query_text=body.query_text,
        workspace_id=body.workspace_id,
        run_id=body.run_id,
        step_id=body.step_id,
        agent_id=body.agent_id,
        top_k=body.top_k,
        source_ids=body.source_ids,
    )
    return KnowledgeRetrieveResponse(**result)


@router.post("/retrieve-managed", response_model=ManagedKnowledgeRetrieveResponse)
async def retrieve_context_managed(
    body: ManagedKnowledgeRetrieveRequest,
    db: AsyncSession = Depends(get_db),
) -> ManagedKnowledgeRetrieveResponse:
    svc = KnowledgeService(db)
    result = await svc.retrieve(
        query_text=body.query_text,
        workspace_id=body.workspace_id,
        run_id=body.run_id,
        step_id=body.step_id,
        agent_id=body.agent_id,
        top_k=body.top_k,
        source_ids=body.source_ids,
        retrieval_profile_id=body.retrieval_profile_id,
        knowledge_profile_id=body.knowledge_profile_id,
    )
    return ManagedKnowledgeRetrieveResponse(**result)


@router.post("/build-context", response_model=BuildKnowledgeContextResponse)
async def build_knowledge_context(
    body: BuildKnowledgeContextRequest,
    db: AsyncSession = Depends(get_db),
) -> BuildKnowledgeContextResponse:
    svc = KnowledgeService(db)
    result = await svc.build_context(
        query_text=body.query_text,
        workspace_id=body.workspace_id,
        run_id=body.run_id,
        step_id=body.step_id,
        agent_id=body.agent_id,
        top_k=body.top_k,
        source_ids=body.source_ids,
        retrieval_profile_id=body.retrieval_profile_id,
        knowledge_profile_id=body.knowledge_profile_id,
        context_build_profile_id=body.context_build_profile_id,
    )
    return BuildKnowledgeContextResponse(**result)
