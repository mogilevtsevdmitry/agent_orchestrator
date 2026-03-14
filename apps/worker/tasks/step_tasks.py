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


def enqueue_run_execution(run_id: str) -> None:
    """Send run execution task to Celery."""
    execute_run.delay(run_id)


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

    settings = get_settings()

    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        registry = AgentRegistryService(session)
        agents = await registry.list_runtime_agents(enabled_only=False)
        agents_map = {a.name: a for a in agents}
        llm = LLMService(settings=settings)
        executor = SequentialExecutor(session, llm)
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

    if needs_followup:
        enqueue_run_execution(run_id)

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
