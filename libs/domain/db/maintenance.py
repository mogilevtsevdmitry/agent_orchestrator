"""Database maintenance routines."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import ArtifactModel, EventModel, LedgerEventModel, LogEventModel, RetrievalLogModel


async def prune_old_records(
    session: AsyncSession,
    *,
    retention_days: int = 30,
    now: datetime | None = None,
) -> dict[str, int]:
    """Delete old operational records based on retention policy."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=retention_days)

    deleted_events = await _delete_older_than(session, EventModel, EventModel.timestamp, cutoff)
    deleted_logs = await _delete_older_than(session, LogEventModel, LogEventModel.created_at, cutoff)
    deleted_artifacts = await _delete_older_than(session, ArtifactModel, ArtifactModel.created_at, cutoff)
    deleted_ledger = await _delete_older_than(session, LedgerEventModel, LedgerEventModel.created_at, cutoff)
    deleted_retrieval_logs = await _delete_older_than(
        session,
        RetrievalLogModel,
        RetrievalLogModel.created_at,
        cutoff,
    )

    await session.commit()

    return {
        "events": deleted_events,
        "logs": deleted_logs,
        "artifacts": deleted_artifacts,
        "ledger": deleted_ledger,
        "retrieval_logs": deleted_retrieval_logs,
    }


async def _delete_older_than(session: AsyncSession, model, column, cutoff: datetime) -> int:
    result = await session.execute(
        delete(model).where(column < cutoff)
    )
    return int(result.rowcount or 0)
