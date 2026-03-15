"""Celery tasks for run and step execution."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from apps.worker.celery_app import celery_app

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine
    from typing import Any

_worker_loop: asyncio.AbstractEventLoop | None = None


def _get_worker_loop() -> asyncio.AbstractEventLoop:
    global _worker_loop
    if _worker_loop is None or _worker_loop.is_closed():
        _worker_loop = asyncio.new_event_loop()
    return _worker_loop


def _run_in_worker_loop(coro: Coroutine[Any, Any, dict]) -> dict:
    loop = _get_worker_loop()
    asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


@celery_app.task(bind=True, name="execute_run", max_retries=3)
def execute_run(self, run_id: str) -> dict:
    """Execute a run asynchronously."""
    return _run_in_worker_loop(_execute_run(run_id))


@celery_app.task(bind=True, name="execute_step", max_retries=3)
def execute_step(self, run_id: str, step_id: str) -> dict:
    """Execute a single step without replaying the entire run."""
    return _run_in_worker_loop(_execute_step(run_id, step_id))


def _dispatch_run_execution(run_id: str, *, queue_name: str = "default", countdown: int = 0) -> None:
    kwargs: dict[str, object] = {"args": [run_id], "queue": queue_name}
    if countdown > 0:
        kwargs["countdown"] = countdown
    execute_run.apply_async(**kwargs)


async def _resolve_run_dispatch_queue(run_id: str) -> str:
    from libs.domain.config import get_settings
    from libs.domain.db.base import get_session_factory
    from libs.domain.db.models import RunModel
    from libs.runtime.queue_policy import resolve_run_queue_policy

    settings = get_settings()
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        run = await session.get(RunModel, run_id)
        if run is None:
            return "default"
        config = run.config if isinstance(run.config, dict) else {}
        return resolve_run_queue_policy(config).queue


def enqueue_run_execution(run_id: str, *, countdown: int = 0, queue_name: str | None = None) -> None:
    """Send run execution task to Celery."""
    if queue_name:
        resolved_queue = queue_name
    else:
        try:
            asyncio.get_running_loop()
            # We're inside an async context (e.g. FastAPI) — cannot use
            # run_until_complete on a new loop safely.  Fall back to the
            # default queue; the worker will resolve the actual queue at
            # execution time if needed.
            resolved_queue = "default"
        except RuntimeError:
            # No running loop — safe to spin up our own.
            resolved_queue = _run_in_worker_loop(_resolve_run_dispatch_queue(run_id))
    _dispatch_run_execution(run_id, queue_name=resolved_queue, countdown=countdown)


def get_run_dispatcher() -> Callable[[str], None]:
    """Helper used by non-FastAPI entrypoints."""
    return enqueue_run_execution


async def _execute_run(run_id: str) -> dict:
    from sqlalchemy import select

    from libs.domain.config import get_settings
    from libs.domain.db.base import get_session_factory
    from libs.domain.db.models import RunModel
    from libs.engine.executor import SequentialExecutor
    from libs.registry.service import AgentRegistryService
    from libs.runtime.llm_service import LLMService
    from libs.runtime.queue_policy import RedisConcurrencyBucketManager, resolve_run_queue_policy

    settings = get_settings()

    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        run = await session.get(RunModel, run_id)
        if run is None:
            return {
                "run_id": run_id,
                "status": "unknown",
                "current_node_id": None,
                "queued_followup": False,
            }
        config = run.config if isinstance(run.config, dict) else {}
        queue_policy = resolve_run_queue_policy(config)
        bucket_manager = RedisConcurrencyBucketManager(settings.redis_url)
        acquired_bucket = await bucket_manager.acquire(run_id=run_id, policy=queue_policy)
        if not acquired_bucket:
            attempts = await bucket_manager.increment_starvation_counter(run_id)
            starvation_exceeded = (
                queue_policy.on_bucket_starvation != "wait"
                and queue_policy.max_bucket_retries > 0
                and attempts >= queue_policy.max_bucket_retries
            )
            if starvation_exceeded:
                await bucket_manager.reset_starvation_counter(run_id)
                run.status = "failed"
                run.error = (
                    f"bucket_starvation: exhausted {attempts} attempts "
                    f"for bucket '{queue_policy.bucket}'"
                )
                if queue_policy.on_bucket_starvation == "replan":
                    run.config = {
                        **(run.config if isinstance(run.config, dict) else {}),
                        "__starvation_replan__": True,
                    }
                await session.commit()
                await bucket_manager.close()
                return {
                    "run_id": run_id,
                    "status": "failed",
                    "current_node_id": None,
                    "queued_followup": False,
                    "bucket_starvation": True,
                    "bucket": queue_policy.bucket,
                }
            await bucket_manager.close()
            _dispatch_run_execution(
                run_id,
                queue_name=queue_policy.queue,
                countdown=queue_policy.requeue_delay_seconds,
            )
            return {
                "run_id": run_id,
                "status": str(run.status),
                "current_node_id": None,
                "queued_followup": True,
                "deferred": True,
                "bucket": queue_policy.bucket,
            }
        await bucket_manager.reset_starvation_counter(run_id)

        registry = AgentRegistryService(session)
        agents = await registry.list_runtime_agents(enabled_only=False)
        agents_map = {a.name: a for a in agents}
        llm = LLMService(settings=settings)
        executor = SequentialExecutor(session, llm)
        try:
            await executor.execute_run(run_id, agents_map)
            result = await session.execute(select(RunModel).where(RunModel.id == run_id))
            run = result.scalar_one_or_none()
            status = run.status if run else "unknown"
            current_node_id = None
            if run and isinstance(run.config, dict):
                runtime = run.config.get("__graph_runtime__")
                if isinstance(runtime, dict):
                    node_id = runtime.get("current_node_id")
                    current_node_id = str(node_id) if node_id else None
            needs_followup = bool(run and executor._is_graph_pipeline(run) and str(status) == "running" and current_node_id)
        finally:
            await bucket_manager.release(run_id=run_id, policy=queue_policy)
            await bucket_manager.close()

    if needs_followup:
        _dispatch_run_execution(run_id, queue_name=queue_policy.queue)

    return {
        "run_id": run_id,
        "status": str(status),
        "current_node_id": current_node_id,
        "queued_followup": needs_followup,
    }


async def _execute_step(run_id: str, step_id: str) -> dict:
    from sqlalchemy import select

    from libs.domain.config import get_settings
    from libs.domain.db.base import get_session_factory
    from libs.domain.db.models import RunModel, StepModel
    from libs.engine.executor import SequentialExecutor
    from libs.registry.service import AgentRegistryService
    from libs.runtime.llm_service import LLMService

    settings = get_settings()

    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        registry = AgentRegistryService(session)
        agents = await registry.list_runtime_agents(enabled_only=False)
        agents_map = {a.name: a for a in agents}
        llm = LLMService(settings=settings)
        executor = SequentialExecutor(session, llm)
        await executor.execute_step(run_id, step_id, agents_map)
        run_status_result = await session.execute(select(RunModel.status).where(RunModel.id == run_id))
        step_status_result = await session.execute(select(StepModel.status).where(StepModel.id == step_id))
        run_status = run_status_result.scalar_one_or_none() or "unknown"
        step_status = step_status_result.scalar_one_or_none() or "unknown"

    return {"run_id": run_id, "step_id": step_id, "status": str(step_status), "run_status": str(run_status)}
