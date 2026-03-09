"""Knowledge management service."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import (
    IngestionJobModel,
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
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
