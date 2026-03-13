"""Knowledge management service."""

from __future__ import annotations

import fnmatch
import hashlib
import math
import re
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import (
    AgentKnowledgeProfileModel,
    ContextBuildProfileModel,
    IngestionJobModel,
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
    KnowledgeEmbeddingModel,
    KnowledgeSourceModel,
    RetrievalLogModel,
    RetrievalProfileModel,
)


def _slugify(text: str) -> str:
    """Convert text to URL-friendly slug."""
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-")


class KnowledgeService:
    """Service for knowledge source, document, chunk, ingestion, and retrieval CRUD."""

    def __init__(self, session: AsyncSession) -> None:
        self._db = session

    # ── Sources ──────────────────────────────────────────────────────────────

    async def create_source(self, data: dict) -> KnowledgeSourceModel:
        """Create a new knowledge source."""
        name = data.get("name", "")
        source = KnowledgeSourceModel(
            id=str(uuid.uuid4()),
            slug=_slugify(name),
            **data,
        )
        self._db.add(source)
        await self._db.commit()
        await self._db.refresh(source)
        return source

    async def list_sources(
        self, workspace_id: str | None = None
    ) -> list[KnowledgeSourceModel]:
        """List knowledge sources, optionally filtered by workspace."""
        stmt = select(KnowledgeSourceModel).order_by(
            KnowledgeSourceModel.created_at.desc()
        )
        if workspace_id is not None:
            stmt = stmt.where(KnowledgeSourceModel.workspace_id == workspace_id)
        return list((await self._db.execute(stmt)).scalars().all())

    async def get_source(self, source_id: str) -> KnowledgeSourceModel | None:
        """Get a knowledge source by ID."""
        return await self._db.get(KnowledgeSourceModel, source_id)

    async def update_source(
        self, source_id: str, data: dict
    ) -> KnowledgeSourceModel | None:
        """Update knowledge source fields. Non-None values in data are applied."""
        source = await self.get_source(source_id)
        if not source:
            return None

        for k, v in data.items():
            if v is not None:
                setattr(source, k, v)

        if "name" in data and data["name"] is not None:
            source.slug = _slugify(str(data["name"]))

        await self._db.commit()
        await self._db.refresh(source)
        return source

    async def enable_source(self, source_id: str) -> KnowledgeSourceModel | None:
        """Enable a knowledge source."""
        source = await self.get_source(source_id)
        if not source:
            return None
        source.is_enabled = True
        await self._db.commit()
        await self._db.refresh(source)
        return source

    async def disable_source(self, source_id: str) -> KnowledgeSourceModel | None:
        """Disable a knowledge source."""
        source = await self.get_source(source_id)
        if not source:
            return None
        source.is_enabled = False
        await self._db.commit()
        await self._db.refresh(source)
        return source

    # ── Documents ────────────────────────────────────────────────────────────

    async def list_documents(self, source_id: str) -> list[KnowledgeDocumentModel]:
        """List all documents belonging to a knowledge source."""
        stmt = (
            select(KnowledgeDocumentModel)
            .where(KnowledgeDocumentModel.source_id == source_id)
            .order_by(KnowledgeDocumentModel.created_at.desc())
        )
        return list((await self._db.execute(stmt)).scalars().all())

    async def get_document(self, doc_id: str) -> KnowledgeDocumentModel | None:
        """Get a knowledge document by ID."""
        return await self._db.get(KnowledgeDocumentModel, doc_id)

    # ── Chunks ───────────────────────────────────────────────────────────────

    async def list_chunks(self, document_id: str) -> list[KnowledgeChunkModel]:
        """List all chunks belonging to a knowledge document."""
        stmt = (
            select(KnowledgeChunkModel)
            .where(KnowledgeChunkModel.document_id == document_id)
            .order_by(KnowledgeChunkModel.chunk_index)
        )
        return list((await self._db.execute(stmt)).scalars().all())

    # ── Ingestion Jobs ────────────────────────────────────────────────────────

    async def create_ingestion_job(
        self, source_id: str, job_type: str
    ) -> IngestionJobModel:
        """Create an ingestion job for a source. Inherits workspace_id from source."""
        source = await self.get_source(source_id)
        workspace_id = source.workspace_id if source else None

        job = IngestionJobModel(
            id=str(uuid.uuid4()),
            source_id=source_id,
            workspace_id=workspace_id,
            job_type=job_type,
            status="pending",
        )
        self._db.add(job)
        await self._db.commit()
        await self._db.refresh(job)
        return job

    async def list_ingestion_jobs(
        self, source_id: str | None = None
    ) -> list[IngestionJobModel]:
        """List ingestion jobs, optionally filtered by source."""
        stmt = select(IngestionJobModel).order_by(IngestionJobModel.created_at.desc())
        if source_id is not None:
            stmt = stmt.where(IngestionJobModel.source_id == source_id)
        return list((await self._db.execute(stmt)).scalars().all())

    async def get_ingestion_job(self, job_id: str) -> IngestionJobModel | None:
        """Get an ingestion job by ID."""
        return await self._db.get(IngestionJobModel, job_id)

    # ── Retrieval Profiles ────────────────────────────────────────────────────

    async def create_retrieval_profile(self, data: dict) -> RetrievalProfileModel:
        """Create a new retrieval profile."""
        name = data.get("name", "")
        profile = RetrievalProfileModel(
            id=str(uuid.uuid4()),
            slug=_slugify(name),
            **data,
        )
        self._db.add(profile)
        await self._db.commit()
        await self._db.refresh(profile)
        return profile

    async def list_retrieval_profiles(self) -> list[RetrievalProfileModel]:
        """List all retrieval profiles."""
        stmt = select(RetrievalProfileModel).order_by(
            RetrievalProfileModel.created_at.desc()
        )
        return list((await self._db.execute(stmt)).scalars().all())

    async def get_retrieval_profile(
        self, profile_id: str
    ) -> RetrievalProfileModel | None:
        """Get a retrieval profile by ID."""
        return await self._db.get(RetrievalProfileModel, profile_id)

    async def update_retrieval_profile(
        self, profile_id: str, data: dict
    ) -> RetrievalProfileModel | None:
        """Update retrieval profile fields. Non-None values in data are applied."""
        profile = await self.get_retrieval_profile(profile_id)
        if not profile:
            return None

        for k, v in data.items():
            if v is not None:
                setattr(profile, k, v)

        if "name" in data and data["name"] is not None:
            profile.slug = _slugify(str(data["name"]))

        await self._db.commit()
        await self._db.refresh(profile)
        return profile

    async def create_agent_knowledge_profile(self, data: dict) -> AgentKnowledgeProfileModel:
        """Create a new agent knowledge profile."""
        name = data.get("name", "")
        profile = AgentKnowledgeProfileModel(
            id=str(uuid.uuid4()),
            slug=_slugify(name),
            **data,
        )
        self._db.add(profile)
        await self._db.commit()
        await self._db.refresh(profile)
        return profile

    async def list_agent_knowledge_profiles(self) -> list[AgentKnowledgeProfileModel]:
        """List all agent knowledge profiles."""
        stmt = select(AgentKnowledgeProfileModel).order_by(
            AgentKnowledgeProfileModel.created_at.desc()
        )
        return list((await self._db.execute(stmt)).scalars().all())

    async def get_agent_knowledge_profile(
        self, profile_id: str
    ) -> AgentKnowledgeProfileModel | None:
        """Get an agent knowledge profile by ID."""
        return await self._db.get(AgentKnowledgeProfileModel, profile_id)

    async def update_agent_knowledge_profile(
        self, profile_id: str, data: dict
    ) -> AgentKnowledgeProfileModel | None:
        """Update an agent knowledge profile."""
        profile = await self.get_agent_knowledge_profile(profile_id)
        if not profile:
            return None

        for key, value in data.items():
            if value is not None:
                setattr(profile, key, value)

        if "name" in data and data["name"] is not None:
            profile.slug = _slugify(str(data["name"]))

        await self._db.commit()
        await self._db.refresh(profile)
        return profile

    async def create_context_build_profile(self, data: dict) -> ContextBuildProfileModel:
        """Create a new context build profile."""
        name = data.get("name", "")
        profile = ContextBuildProfileModel(
            id=str(uuid.uuid4()),
            slug=_slugify(name),
            **data,
        )
        self._db.add(profile)
        await self._db.commit()
        await self._db.refresh(profile)
        return profile

    async def list_context_build_profiles(self) -> list[ContextBuildProfileModel]:
        """List all context build profiles."""
        stmt = select(ContextBuildProfileModel).order_by(ContextBuildProfileModel.created_at.desc())
        return list((await self._db.execute(stmt)).scalars().all())

    async def get_context_build_profile(
        self, profile_id: str
    ) -> ContextBuildProfileModel | None:
        """Get a context build profile by ID."""
        return await self._db.get(ContextBuildProfileModel, profile_id)

    async def update_context_build_profile(
        self, profile_id: str, data: dict
    ) -> ContextBuildProfileModel | None:
        """Update a context build profile."""
        profile = await self.get_context_build_profile(profile_id)
        if not profile:
            return None

        for key, value in data.items():
            if value is not None:
                setattr(profile, key, value)

        if "name" in data and data["name"] is not None:
            profile.slug = _slugify(str(data["name"]))

        await self._db.commit()
        await self._db.refresh(profile)
        return profile

    # ── Retrieval Logs ────────────────────────────────────────────────────────

    async def list_retrieval_logs(
        self,
        workspace_id: str | None = None,
        run_id: str | None = None,
        limit: int = 50,
    ) -> list[RetrievalLogModel]:
        """List retrieval logs, optionally filtered by workspace and/or run."""
        stmt = select(RetrievalLogModel).order_by(
            RetrievalLogModel.created_at.desc()
        )
        if workspace_id is not None:
            stmt = stmt.where(RetrievalLogModel.workspace_id == workspace_id)
        if run_id is not None:
            stmt = stmt.where(RetrievalLogModel.run_id == run_id)
        stmt = stmt.limit(limit)
        return list((await self._db.execute(stmt)).scalars().all())

    async def get_retrieval_log(self, log_id: str) -> RetrievalLogModel | None:
        """Get a retrieval log by ID."""
        return await self._db.get(RetrievalLogModel, log_id)

    # ── Ingestion Runtime ────────────────────────────────────────────────────

    async def run_ingestion_job(self, job_id: str) -> IngestionJobModel | None:
        """Execute ingestion job end-to-end for local file/directory sources."""
        job = await self.get_ingestion_job(job_id)
        if not job:
            return None

        source = await self.get_source(job.source_id)
        if not source:
            job.status = "failed"
            job.error_summary = "Knowledge source not found"
            job.finished_at = datetime.now(UTC)
            await self._db.commit()
            await self._db.refresh(job)
            return job

        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.error_summary = None
        await self._db.flush()

        discovered = 0
        processed = 0
        failed = 0
        chunks_created = 0

        try:
            files = self._iter_source_files(source)
            for path in files:
                discovered += 1
                try:
                    text = self._read_text(path)
                    if not text.strip():
                        continue

                    document = await self._upsert_document(source, path, text)
                    chunk_count, embedding_count = await self._replace_chunks(source, document, text)
                    processed += 1
                    chunks_created += chunk_count
                    job.embeddings_created += embedding_count
                except Exception:
                    failed += 1

            job.documents_discovered = discovered
            job.documents_processed = processed
            job.documents_failed = failed
            job.chunks_created = chunks_created
            job.status = "completed" if failed == 0 else "partial_failure"
            job.finished_at = datetime.now(UTC)

            source.last_scanned_at = datetime.now(UTC)
            source.last_indexed_at = datetime.now(UTC)
            source.status = "indexed" if failed == 0 else "error"
            source.last_error = None if failed == 0 else f"Failed to process {failed} files"
            source.documents_count = await self._count_documents(source.id)
            source.chunks_count = await self._count_chunks(source.id)

            await self._db.commit()
            await self._db.refresh(job)
            return job
        except Exception as exc:
            job.status = "failed"
            job.error_summary = str(exc)
            job.finished_at = datetime.now(UTC)
            source.status = "error"
            source.last_error = str(exc)
            await self._db.commit()
            await self._db.refresh(job)
            return job

    # ── Retrieval Runtime ────────────────────────────────────────────────────

    async def retrieve(
        self,
        *,
        query_text: str,
        workspace_id: str | None = None,
        run_id: str | None = None,
        step_id: str | None = None,
        agent_id: str | None = None,
        top_k: int = 5,
        source_ids: list[str] | None = None,
        retrieval_profile_id: str | None = None,
        knowledge_profile_id: str | None = None,
        autocommit: bool = True,
    ) -> dict:
        """Retrieve top chunks using semantic-first scoring and write retrieval log."""
        started = time.perf_counter()
        top_k = max(1, min(int(top_k), 50))
        source_filter: set[str] | None = set(source_ids or []) if source_ids else None
        source_type_filter: set[str] | None = None
        max_context_tokens = 4000

        retrieval_profile = None
        if retrieval_profile_id:
            retrieval_profile = await self.get_retrieval_profile(retrieval_profile_id)
            if retrieval_profile:
                top_k = max(1, min(int(retrieval_profile.top_k or top_k), 50))
                max_context_tokens = max(int(retrieval_profile.max_context_tokens or max_context_tokens), 0)
                if (
                    retrieval_profile.source_scope_mode == "selected"
                    and isinstance(retrieval_profile.allowed_source_ids_json, list)
                ):
                    profile_sources = set(retrieval_profile.allowed_source_ids_json)
                    source_filter = profile_sources if source_filter is None else source_filter & profile_sources

        if knowledge_profile_id:
            knowledge_profile = await self.get_agent_knowledge_profile(knowledge_profile_id)
            if knowledge_profile:
                if not retrieval_profile and knowledge_profile.retrieval_profile_id:
                    retrieval_profile_id = knowledge_profile.retrieval_profile_id
                    retrieval_profile = await self.get_retrieval_profile(retrieval_profile_id)
                    if retrieval_profile:
                        top_k = max(1, min(int(retrieval_profile.top_k or top_k), 50))
                        max_context_tokens = max(
                            int(retrieval_profile.max_context_tokens or max_context_tokens),
                            0,
                        )
                        if (
                            retrieval_profile.source_scope_mode == "selected"
                            and isinstance(retrieval_profile.allowed_source_ids_json, list)
                        ):
                            profile_sources = set(retrieval_profile.allowed_source_ids_json)
                            source_filter = (
                                profile_sources if source_filter is None else source_filter & profile_sources
                            )
                if (
                    isinstance(knowledge_profile.allowed_source_ids_json, list)
                    and knowledge_profile.allowed_source_ids_json
                ):
                    profile_sources = set(knowledge_profile.allowed_source_ids_json)
                    source_filter = profile_sources if source_filter is None else source_filter & profile_sources
                if (
                    isinstance(knowledge_profile.allowed_source_types_json, list)
                    and knowledge_profile.allowed_source_types_json
                ):
                    source_type_filter = set(knowledge_profile.allowed_source_types_json)
        tokens = _tokenize(query_text)

        stmt = select(KnowledgeChunkModel)
        if workspace_id is not None:
            stmt = stmt.where(KnowledgeChunkModel.workspace_id == workspace_id)
        if source_filter is not None:
            if not source_filter:
                chunks: list[KnowledgeChunkModel] = []
            else:
                stmt = stmt.where(KnowledgeChunkModel.source_id.in_(sorted(source_filter)))
                chunks = list((await self._db.execute(stmt)).scalars().all())
        else:
            chunks = list((await self._db.execute(stmt)).scalars().all())

        if source_type_filter:
            source_types = await self._load_source_types({chunk.source_id for chunk in chunks})
            chunks = [
                chunk
                for chunk in chunks
                if source_types.get(chunk.source_id) in source_type_filter
            ]

        embeddings_by_chunk = await self._load_embeddings([chunk.id for chunk in chunks])
        query_embedding = _build_embedding_vector(query_text)

        scored: list[tuple[float, float, int, KnowledgeChunkModel]] = []
        for chunk in chunks:
            content = (chunk.content or "").lower()
            keyword_score = sum(content.count(token) for token in tokens)
            semantic_score = _cosine_similarity(
                query_embedding,
                embeddings_by_chunk.get(chunk.id) or _build_embedding_vector(chunk.content or ""),
            )
            combined_score = (semantic_score * 1000.0) + (keyword_score * 25.0)
            if combined_score > 0:
                scored.append((combined_score, semantic_score, keyword_score, chunk))

        scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        selected: list[KnowledgeChunkModel] = []
        estimated_context_tokens = 0
        truncated = False
        for _, _, _, chunk in scored:
            chunk_tokens = int(chunk.token_count or 0)
            if len(selected) >= top_k:
                truncated = True
                break
            if max_context_tokens > 0 and selected and estimated_context_tokens + chunk_tokens > max_context_tokens:
                truncated = True
                break
            selected.append(chunk)
            estimated_context_tokens += chunk_tokens
            if max_context_tokens > 0 and estimated_context_tokens >= max_context_tokens:
                truncated = len(scored) > len(selected)
                break

        matched_ids = [chunk.id for _, _, _, chunk in scored]
        selected_ids = [chunk.id for chunk in selected]
        latency_ms = int((time.perf_counter() - started) * 1000)
        if len(selected_ids) < min(len(scored), top_k):
            truncated = True

        log = RetrievalLogModel(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            run_id=run_id,
            step_id=step_id,
            agent_id=agent_id,
            query_text=query_text,
            retrieval_profile_id=retrieval_profile_id,
            matched_chunk_ids_json=matched_ids,
            selected_chunk_ids_json=selected_ids,
            total_candidates=len(matched_ids),
            selected_count=len(selected_ids),
            latency_ms=latency_ms,
            estimated_context_tokens=estimated_context_tokens,
            truncated=truncated,
        )
        self._db.add(log)
        await self._db.flush()
        if autocommit:
            await self._db.commit()

        return {
            "log_id": log.id,
            "query_text": query_text,
            "retrieval_profile_id": retrieval_profile_id,
            "knowledge_profile_id": knowledge_profile_id,
            "latency_ms": latency_ms,
            "selected_count": len(selected),
            "estimated_context_tokens": estimated_context_tokens,
            "truncated": truncated,
            "chunks": [
                {
                    "id": chunk.id,
                    "document_id": chunk.document_id,
                    "source_id": chunk.source_id,
                    "content": chunk.content,
                    "token_count": chunk.token_count,
                    "char_count": chunk.char_count,
                    "heading_context": chunk.heading_context,
                    "score": int(round(next(score for score, _, _, c in scored if c.id == chunk.id))),
                }
                for chunk in selected
            ],
        }

    async def build_context(
        self,
        *,
        query_text: str,
        workspace_id: str | None = None,
        run_id: str | None = None,
        step_id: str | None = None,
        agent_id: str | None = None,
        top_k: int = 5,
        source_ids: list[str] | None = None,
        retrieval_profile_id: str | None = None,
        knowledge_profile_id: str | None = None,
        context_build_profile_id: str | None = None,
    ) -> dict:
        """Retrieve chunks and assemble a context payload according to a build profile."""
        knowledge_profile = None
        if knowledge_profile_id:
            knowledge_profile = await self.get_agent_knowledge_profile(knowledge_profile_id)
            if knowledge_profile and not context_build_profile_id:
                context_build_profile_id = knowledge_profile.context_build_profile_id

        retrieval = await self.retrieve(
            query_text=query_text,
            workspace_id=workspace_id,
            run_id=run_id,
            step_id=step_id,
            agent_id=agent_id,
            top_k=top_k,
            source_ids=source_ids,
            retrieval_profile_id=retrieval_profile_id,
            knowledge_profile_id=knowledge_profile_id,
            autocommit=False,
        )

        profile = None
        if context_build_profile_id:
            profile = await self.get_context_build_profile(context_build_profile_id)

        max_tokens = int(profile.max_tokens) if profile and profile.max_tokens else 4000
        diversity_limit = (
            max(int(profile.diversity_limit_per_document), 1)
            if profile and profile.diversity_limit_per_document
            else 3
        )
        include_citations = bool(profile.include_citations) if profile else True
        preserve_headings = bool(profile.preserve_headings) if profile else True
        group_by_document = bool(profile.group_by_document) if profile else True

        grouped: dict[str, list[dict]] = {}
        document_counts: dict[str, int] = {}
        selected_chunks: list[dict] = []
        estimated_tokens = 0
        truncated = bool(retrieval.get("truncated"))

        for chunk in retrieval.get("chunks", []):
            document_id = str(chunk.get("document_id", ""))
            current_count = document_counts.get(document_id, 0)
            if current_count >= diversity_limit:
                truncated = True
                continue
            chunk_tokens = int(chunk.get("token_count", 0) or 0)
            if max_tokens > 0 and selected_chunks and estimated_tokens + chunk_tokens > max_tokens:
                truncated = True
                break
            selected_chunks.append(chunk)
            estimated_tokens += chunk_tokens
            document_counts[document_id] = current_count + 1
            grouped.setdefault(document_id, []).append(chunk)

        blocks: list[str] = []
        ordered_groups = grouped.items() if group_by_document else [("__flat__", selected_chunks)]
        for document_id, chunks in ordered_groups:
            if group_by_document and document_id != "__flat__":
                header = f"Document {document_id}"
                blocks.append(f"## {header}")
            for chunk in chunks:
                content = str(chunk.get("content", "")).strip()
                if not content:
                    continue
                if preserve_headings and isinstance(chunk.get("heading_context"), str):
                    heading_context = str(chunk.get("heading_context", "")).strip()
                    if heading_context:
                        content = f"{heading_context}\n{content}"
                if include_citations:
                    citation = f"[{chunk.get('source_id')}:{chunk.get('document_id')}#{chunk.get('id')}]"
                    content = f"{content}\n{citation}"
                blocks.append(content)

        context_text = "\n\n".join(blocks).strip()
        if not context_text:
            context_text = "No relevant context found."

        await self._db.commit()

        return {
            "retrieval_log_id": retrieval["log_id"],
            "retrieval_profile_id": retrieval.get("retrieval_profile_id"),
            "knowledge_profile_id": knowledge_profile_id,
            "context_build_profile_id": context_build_profile_id,
            "estimated_tokens": estimated_tokens,
            "truncated": truncated,
            "selected_chunk_ids": [str(chunk.get("id")) for chunk in selected_chunks],
            "citations": [
                {
                    "chunk_id": str(chunk.get("id")),
                    "document_id": str(chunk.get("document_id")),
                    "source_id": str(chunk.get("source_id")),
                }
                for chunk in selected_chunks
            ],
            "context_text": context_text,
        }

    # ── Internal Helpers ─────────────────────────────────────────────────────

    def _iter_source_files(self, source: KnowledgeSourceModel) -> list[Path]:
        if source.type == "local_file":
            candidates = [Path(source.source_uri or source.root_path).expanduser().resolve()]
        else:
            root = Path(source.root_path or source.source_uri).expanduser().resolve()
            if not root.exists() or not root.is_dir():
                return []
            candidates = [p for p in root.rglob("*") if p.is_file()]

        include = list(source.include_patterns or [])
        exclude = list(source.exclude_patterns or [])
        allowlist = set(_normalize_extension(ext) for ext in (source.file_type_allowlist or []))
        max_size = int(source.max_file_size_bytes or 10485760)
        allow_hidden = bool(source.allow_hidden_files)

        selected: list[Path] = []
        for path in candidates:
            if not allow_hidden and any(part.startswith(".") for part in path.parts):
                continue
            if path.stat().st_size > max_size:
                continue

            ext = _normalize_extension(path.suffix)
            if allowlist and ext not in allowlist:
                continue

            path_str = str(path)
            if include and not any(fnmatch.fnmatch(path_str, pattern) for pattern in include):
                continue
            if exclude and any(fnmatch.fnmatch(path_str, pattern) for pattern in exclude):
                continue
            selected.append(path)

        return selected

    @staticmethod
    def _read_text(path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="ignore")

    async def _upsert_document(
        self,
        source: KnowledgeSourceModel,
        path: Path,
        text: str,
    ) -> KnowledgeDocumentModel:
        existing = await self._db.execute(
            select(KnowledgeDocumentModel).where(
                KnowledgeDocumentModel.source_id == source.id,
                KnowledgeDocumentModel.path == str(path),
            )
        )
        doc = existing.scalar_one_or_none()

        checksum = hashlib.sha256(text.encode("utf-8")).hexdigest()
        relative_path = ""
        root = source.root_path or source.source_uri
        if root:
            try:
                relative_path = str(path.relative_to(Path(root).expanduser().resolve()))
            except Exception:
                relative_path = path.name

        if not doc:
            doc = KnowledgeDocumentModel(
                id=str(uuid.uuid4()),
                source_id=source.id,
                workspace_id=source.workspace_id,
                path=str(path),
                relative_path=relative_path,
                name=path.name,
                extension=path.suffix,
                mime_type="text/plain",
                checksum=checksum,
                size_bytes=len(text.encode("utf-8")),
                status="indexed",
                title=path.stem,
                raw_text_length=len(text),
                normalized_text_length=len(text),
                last_seen_at=datetime.now(UTC),
                last_indexed_at=datetime.now(UTC),
            )
            self._db.add(doc)
            await self._db.flush()
            return doc

        doc.relative_path = relative_path
        doc.name = path.name
        doc.extension = path.suffix
        doc.checksum = checksum
        doc.size_bytes = len(text.encode("utf-8"))
        doc.status = "indexed"
        doc.title = path.stem
        doc.raw_text_length = len(text)
        doc.normalized_text_length = len(text)
        doc.last_seen_at = datetime.now(UTC)
        doc.last_indexed_at = datetime.now(UTC)
        await self._db.flush()
        return doc

    async def _replace_chunks(
        self,
        source: KnowledgeSourceModel,
        document: KnowledgeDocumentModel,
        text: str,
    ) -> tuple[int, int]:
        existing_chunk_ids = list(
            (
                await self._db.execute(
                    select(KnowledgeChunkModel.id).where(KnowledgeChunkModel.document_id == document.id)
                )
            ).scalars().all()
        )
        if existing_chunk_ids:
            await self._db.execute(
                delete(KnowledgeEmbeddingModel).where(KnowledgeEmbeddingModel.chunk_id.in_(existing_chunk_ids))
            )
        await self._db.execute(delete(KnowledgeChunkModel).where(KnowledgeChunkModel.document_id == document.id))
        chunks = _chunk_text(text)
        embeddings_created = 0
        for idx, content in enumerate(chunks):
            chunk_id = str(uuid.uuid4())
            embedding_vector = _build_embedding_vector(content)
            self._db.add(
                KnowledgeChunkModel(
                    id=chunk_id,
                    document_id=document.id,
                    source_id=source.id,
                    workspace_id=source.workspace_id,
                    chunk_index=idx,
                    content=content,
                    token_count=len(content.split()),
                    char_count=len(content),
                    section_path="",
                    heading_context="",
                    language="",
                    metadata_json={},
                    embedding_status="completed",
                )
            )
            self._db.add(
                KnowledgeEmbeddingModel(
                    id=str(uuid.uuid4()),
                    chunk_id=chunk_id,
                    embedding_model="local-hash-v1",
                    vector_dimensions=len(embedding_vector),
                    embedding_vector=embedding_vector,
                )
            )
            embeddings_created += 1
        document.chunks_count = len(chunks)
        document.section_count = len(chunks)
        await self._db.flush()
        return len(chunks), embeddings_created

    async def _load_embeddings(self, chunk_ids: list[str]) -> dict[str, list[float]]:
        if not chunk_ids:
            return {}
        result = await self._db.execute(
            select(KnowledgeEmbeddingModel).where(KnowledgeEmbeddingModel.chunk_id.in_(chunk_ids))
        )
        embeddings: dict[str, list[float]] = {}
        for row in result.scalars().all():
            vector = row.embedding_vector if isinstance(row.embedding_vector, list) else []
            embeddings[row.chunk_id] = [float(value) for value in vector]
        return embeddings

    async def _load_source_types(self, source_ids: set[str]) -> dict[str, str]:
        if not source_ids:
            return {}
        result = await self._db.execute(
            select(KnowledgeSourceModel.id, KnowledgeSourceModel.type).where(
                KnowledgeSourceModel.id.in_(sorted(source_ids))
            )
        )
        return {source_id: source_type for source_id, source_type in result.all()}

    async def _count_documents(self, source_id: str) -> int:
        result = await self._db.execute(
            select(func.count())
            .select_from(KnowledgeDocumentModel)
            .where(KnowledgeDocumentModel.source_id == source_id)
        )
        return int(result.scalar_one() or 0)

    async def _count_chunks(self, source_id: str) -> int:
        result = await self._db.execute(
            select(func.count())
            .select_from(KnowledgeChunkModel)
            .where(KnowledgeChunkModel.source_id == source_id)
        )
        return int(result.scalar_one() or 0)


def _normalize_extension(extension: str) -> str:
    ext = extension.strip().lower()
    if not ext:
        return ext
    if not ext.startswith("."):
        return "." + ext
    return ext


def _chunk_text(text: str, max_chars: int = 1200) -> list[str]:
    normalized = text.replace("\r\n", "\n").strip()
    if not normalized:
        return []

    paragraphs = [p.strip() for p in normalized.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if not current:
            current = paragraph
            continue
        if len(current) + 2 + len(paragraph) <= max_chars:
            current = f"{current}\n\n{paragraph}"
        else:
            chunks.append(current)
            current = paragraph
    if current:
        chunks.append(current)
    return chunks


def _tokenize(text: str) -> list[str]:
    raw_tokens = re.findall(r"\w+", text.lower())
    return [token for token in raw_tokens if len(token) >= 2]


def _char_ngrams(text: str, n: int = 3) -> list[str]:
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    if not normalized:
        return []
    if len(normalized) <= n:
        return [normalized]
    return [normalized[index:index + n] for index in range(len(normalized) - n + 1)]


def _build_embedding_vector(text: str, dimensions: int = 96) -> list[float]:
    features = [f"tok:{token}" for token in _tokenize(text)]
    features.extend(f"chr:{ngram}" for ngram in _char_ngrams(text))
    vector = [0.0] * dimensions
    if not features:
        return vector

    for feature in features:
        index = int(hashlib.sha256(feature.encode("utf-8")).hexdigest(), 16) % dimensions
        vector[index] += 1.0

    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 0:
        return vector
    return [value / norm for value in vector]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right:
        return 0.0
    size = min(len(left), len(right))
    if size == 0:
        return 0.0
    return sum(left[index] * right[index] for index in range(size))
