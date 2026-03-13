"""Tests for worker step tasks."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from apps.worker.tasks import step_tasks
from libs.domain.db.models import RunModel, StepModel
from libs.domain.enums import RunStatus, StepStatus


def test_execute_step_task_uses_step_executor(monkeypatch):
    runner = Mock(return_value={"status": "ok"})
    worker_coro = Mock(return_value="step-coro")
    monkeypatch.setattr(step_tasks, "_run_in_worker_loop", runner)
    monkeypatch.setattr(step_tasks, "_execute_step", worker_coro)

    result = step_tasks.execute_step.run("run-1", "step-1")

    assert result == {"status": "ok"}
    worker_coro.assert_called_once_with("run-1", "step-1")
    runner.assert_called_once_with("step-coro")


@pytest.mark.asyncio
async def test_execute_step_helper_calls_executor_step_method(db_session, monkeypatch):
    run = RunModel(id="run-1", user_task="Implement feature", status=RunStatus.CREATED)
    step = StepModel(
        id="step-1",
        run_id="run-1",
        agent_name="developer",
        instruction="Implement feature",
        order=0,
        status=StepStatus.PENDING,
    )
    db_session.add(run)
    db_session.add(step)
    await db_session.commit()

    class SessionContext:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class FakeRegistry:
        def __init__(self, session):
            self._session = session

        async def list_runtime_agents(self, *, enabled_only: bool):
            assert enabled_only is False
            return [SimpleNamespace(name="developer")]

    class FakeExecutor:
        def __init__(self, session, llm):
            self._session = session
            self._llm = llm

        async def execute_step(self, run_id: str, step_id: str, agents_map: dict[str, object]) -> None:
            assert sorted(agents_map.keys()) == ["developer"]
            run_model = await self._session.get(RunModel, run_id)
            step_model = await self._session.get(StepModel, step_id)
            assert run_model is not None
            assert step_model is not None
            run_model.status = RunStatus.RUNNING
            step_model.status = StepStatus.COMPLETED
            await self._session.commit()

    monkeypatch.setattr("libs.domain.config.get_settings", lambda: SimpleNamespace(database_url="sqlite+aiosqlite://"))
    monkeypatch.setattr("libs.domain.db.base.get_session_factory", lambda _url: (lambda: SessionContext(db_session)))
    monkeypatch.setattr("libs.registry.service.AgentRegistryService", FakeRegistry)
    monkeypatch.setattr("libs.runtime.llm_service.LLMService", lambda settings: SimpleNamespace(settings=settings))
    monkeypatch.setattr("libs.engine.executor.SequentialExecutor", FakeExecutor)

    result = await step_tasks._execute_step("run-1", "step-1")

    assert result == {
        "run_id": "run-1",
        "step_id": "step-1",
        "status": "completed",
        "run_status": "running",
    }
