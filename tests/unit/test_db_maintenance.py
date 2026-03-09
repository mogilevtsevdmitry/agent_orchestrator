"""Tests for DB maintenance pruning."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from libs.domain.db.maintenance import prune_old_records
from libs.domain.db.models import ArtifactModel, EventModel, LedgerEventModel, LogEventModel, RetrievalLogModel


@pytest.mark.asyncio
async def test_prune_old_records(db_session) -> None:
    now = datetime.now(UTC)
    old_ts = now - timedelta(days=45)
    fresh_ts = now - timedelta(days=5)

    db_session.add(EventModel(id=str(uuid4()), event_type="step_started", timestamp=old_ts))
    db_session.add(EventModel(id=str(uuid4()), event_type="step_started", timestamp=fresh_ts))

    db_session.add(
        LogEventModel(
            id=str(uuid4()),
            run_id=str(uuid4()),
            level="info",
            message="old log",
            created_at=old_ts,
        )
    )
    db_session.add(
        LogEventModel(
            id=str(uuid4()),
            run_id=str(uuid4()),
            level="info",
            message="new log",
            created_at=fresh_ts,
        )
    )

    db_session.add(
        ArtifactModel(
            id=str(uuid4()),
            run_id=str(uuid4()),
            step_id=str(uuid4()),
            path="/tmp/old-artifact.txt",
            created_at=old_ts,
        )
    )
    db_session.add(
        ArtifactModel(
            id=str(uuid4()),
            run_id=str(uuid4()),
            step_id=str(uuid4()),
            path="/tmp/new-artifact.txt",
            created_at=fresh_ts,
        )
    )

    db_session.add(
        LedgerEventModel(
            id=str(uuid4()),
            run_id=str(uuid4()),
            step_id=str(uuid4()),
            created_at=old_ts,
        )
    )
    db_session.add(
        LedgerEventModel(
            id=str(uuid4()),
            run_id=str(uuid4()),
            step_id=str(uuid4()),
            created_at=fresh_ts,
        )
    )

    db_session.add(
        RetrievalLogModel(
            id=str(uuid4()),
            query_text="old retrieval",
            created_at=old_ts,
        )
    )
    db_session.add(
        RetrievalLogModel(
            id=str(uuid4()),
            query_text="new retrieval",
            created_at=fresh_ts,
        )
    )
    await db_session.commit()

    stats = await prune_old_records(db_session, retention_days=30, now=now)

    assert stats["events"] == 1
    assert stats["logs"] == 1
    assert stats["artifacts"] == 1
    assert stats["ledger"] == 1
    assert stats["retrieval_logs"] == 1

    events = (await db_session.execute(select(EventModel))).scalars().all()
    logs = (await db_session.execute(select(LogEventModel))).scalars().all()
    artifacts = (await db_session.execute(select(ArtifactModel))).scalars().all()
    ledger = (await db_session.execute(select(LedgerEventModel))).scalars().all()
    retrieval = (await db_session.execute(select(RetrievalLogModel))).scalars().all()

    assert len(events) == 1
    assert len(logs) == 1
    assert len(artifacts) == 1
    assert len(ledger) == 1
    assert len(retrieval) == 1
