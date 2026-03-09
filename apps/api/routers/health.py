"""Health check endpoint."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db, get_config
from apps.api.schemas.responses import HealthDetailsResponse, HealthResponse, MetricsSummaryResponse
from libs.domain.config import Settings
from libs.domain.db.base import get_session_factory
from libs.domain.db.models import ApprovalModel, EventModel, RunModel
from libs.domain.enums import ApprovalStatus

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse()


@router.get("/health/details", response_model=HealthDetailsResponse)
async def health_details(
    config: Settings = Depends(get_config),
) -> HealthDetailsResponse:
    checks: dict[str, str] = {}
    status = "ok"

    # DB check
    try:
        factory = get_session_factory(config.database_url)
        async with factory() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
        status = "degraded"

    # Redis check
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(config.redis_url, decode_responses=True)
        await client.ping()
        await client.aclose()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "error"
        status = "degraded"

    return HealthDetailsResponse(
        status=status,
        checks=checks,
        timestamp=datetime.now(UTC),
    )


@router.get("/health/metrics", response_model=MetricsSummaryResponse)
async def health_metrics(
    db: AsyncSession = Depends(get_db),
) -> MetricsSummaryResponse:
    runs_total_result = await db.execute(select(func.count()).select_from(RunModel))
    runs_total = int(runs_total_result.scalar_one() or 0)

    runs_status_result = await db.execute(
        select(RunModel.status, func.count())
        .group_by(RunModel.status)
    )
    runs_by_status = {
        str(status): int(count)
        for status, count in runs_status_result.all()
    }

    pending_approvals_result = await db.execute(
        select(func.count())
        .select_from(ApprovalModel)
        .where(ApprovalModel.status == ApprovalStatus.PENDING)
    )
    pending_approvals = int(pending_approvals_result.scalar_one() or 0)

    events_cutoff = datetime.now(UTC) - timedelta(hours=1)
    events_last_hour_result = await db.execute(
        select(func.count())
        .select_from(EventModel)
        .where(EventModel.timestamp >= events_cutoff)
    )
    events_last_hour = int(events_last_hour_result.scalar_one() or 0)

    return MetricsSummaryResponse(
        runs_total=runs_total,
        runs_by_status=runs_by_status,
        pending_approvals=pending_approvals,
        events_last_hour=events_last_hour,
        generated_at=datetime.now(UTC),
    )
