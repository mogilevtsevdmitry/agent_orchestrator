"""Scheduler service for periodic tasks."""

from __future__ import annotations

import asyncio
import signal
from datetime import UTC, datetime

from libs.observability.logger import get_logger, setup_logging

logger = get_logger("scheduler")


class SchedulerService:
    """Runs periodic maintenance jobs."""

    def __init__(self) -> None:
        self._running = False
        self._jobs: list[tuple[str, int, callable]] = []

    def add_job(self, name: str, interval_seconds: int, func: callable) -> None:
        self._jobs.append((name, interval_seconds, func))

    async def start(self) -> None:
        self._running = True
        logger.info("scheduler_started", jobs=len(self._jobs))

        tasks = [asyncio.create_task(self._run_job(name, interval, func)) for name, interval, func in self._jobs]

        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            logger.info("scheduler_stopped")

    async def stop(self) -> None:
        self._running = False

    async def _run_job(self, name: str, interval: int, func: callable) -> None:
        while self._running:
            try:
                if asyncio.iscoroutinefunction(func):
                    await func()
                else:
                    func()
                logger.info("job_completed", job=name)
            except Exception as e:
                logger.error("job_failed", job=name, error=str(e))
            await asyncio.sleep(interval)


async def check_expired_approvals() -> None:
    """Check for expired approvals and mark them."""
    from libs.domain.db.base import get_session_factory
    from libs.engine.approval import ApprovalService

    from libs.domain.config import get_settings

    settings = get_settings()
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        svc = ApprovalService(session)
        count = await svc.expire_overdue()
        if count:
            logger.info("approvals_expired", count=count)
        await session.commit()


async def check_stuck_runs() -> None:
    """Detect runs stuck in 'running' state beyond timeout."""
    from datetime import timedelta

    from sqlalchemy import select

    from libs.domain.config import get_settings
    from libs.domain.db.base import get_session_factory
    from libs.domain.db.models import RunModel
    from libs.domain.enums import RunStatus

    settings = get_settings()
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        cutoff = datetime.now(UTC) - timedelta(minutes=30)
        result = await session.execute(
            select(RunModel).where(
                RunModel.status == RunStatus.RUNNING,
                RunModel.updated_at < cutoff,
            )
        )
        stuck = result.scalars().all()
        for run in stuck:
            run.status = RunStatus.FAILED
            logger.warning("stuck_run_failed", run_id=run.id)
        if stuck:
            await session.commit()


async def prune_operational_data() -> None:
    """Prune old events/logs/artifacts/ledger data based on retention settings."""
    from libs.domain.config import get_settings
    from libs.domain.db.base import get_session_factory
    from libs.domain.db.maintenance import prune_old_records

    settings = get_settings()
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        stats = await prune_old_records(session, retention_days=settings.data_retention_days)
        total_deleted = sum(stats.values())
        if total_deleted:
            logger.info("maintenance_pruned_data", retention_days=settings.data_retention_days, **stats)


def main() -> None:
    setup_logging(json_output=True)

    scheduler = SchedulerService()
    scheduler.add_job("expire_approvals", 60, check_expired_approvals)
    scheduler.add_job("check_stuck_runs", 300, check_stuck_runs)
    scheduler.add_job("prune_operational_data", 3600, prune_operational_data)

    loop = asyncio.new_event_loop()

    def _shutdown(sig, frame):
        loop.call_soon_threadsafe(lambda: asyncio.ensure_future(scheduler.stop()))

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    loop.run_until_complete(scheduler.start())


if __name__ == "__main__":
    main()
