"""Celery tasks for step execution."""

from __future__ import annotations

import asyncio

from apps.worker.celery_app import celery_app


@celery_app.task(bind=True, name="execute_step", max_retries=3)
def execute_step(self, run_id: str, step_id: str) -> dict:
    """Execute a single step asynchronously."""
    return asyncio.run(_execute_step(run_id, step_id))


async def _execute_step(run_id: str, step_id: str) -> dict:
    from libs.domain.config import get_settings
    from libs.domain.db.base import get_session_factory
    from libs.engine.executor import SequentialExecutor
    from libs.registry.loader import scan_agents_dir
    from libs.runtime.llm_service import LLMService

    settings = get_settings()
    agents = scan_agents_dir(settings.agents_dir)
    agents_map = {a.name: a for a in agents}

    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        llm = LLMService(api_base=settings.litellm_api_base, api_key=settings.litellm_api_key)
        executor = SequentialExecutor(session, llm)
        await executor.execute_run(run_id, agents_map)

    return {"run_id": run_id, "status": "completed"}
