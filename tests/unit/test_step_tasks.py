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


def test_execute_run_task_uses_run_executor(monkeypatch):
    runner = Mock(return_value={"status": "ok"})
    worker_coro = Mock(return_value="run-coro")
    monkeypatch.setattr(step_tasks, "_run_in_worker_loop", runner)
    monkeypatch.setattr(step_tasks, "_execute_run", worker_coro)

    result = step_tasks.execute_run.run("run-1")

    assert result == {"status": "ok"}
    worker_coro.assert_called_once_with("run-1")
    runner.assert_called_once_with("run-coro")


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

    monkeypatch.setattr(
        "libs.domain.config.get_settings",
        lambda: SimpleNamespace(database_url="sqlite+aiosqlite://", redis_url="redis://localhost:6379/0"),
    )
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


@pytest.mark.asyncio
async def test_execute_run_helper_requeues_graph_follow_up(db_session, monkeypatch):
    run = RunModel(
        id="run-graph",
        user_task="Build feature",
        status=RunStatus.READY,
        pipeline={"version": "graph_v1", "nodes": [], "edges": []},
        config={"__graph_runtime__": {"current_node_id": "agent-1"}},
    )
    db_session.add(run)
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
            return []

    class FakeExecutor:
        def __init__(self, session, llm):
            self._session = session
            self._llm = llm

        async def execute_run(self, run_id: str, agents_map: dict[str, object]) -> None:
            run_model = await self._session.get(RunModel, run_id)
            assert run_model is not None
            run_model.status = RunStatus.RUNNING
            run_model.config = {"__graph_runtime__": {"current_node_id": "end-1"}}
            await self._session.commit()

        def _is_graph_pipeline(self, run_model: RunModel) -> bool:
            return True

    dispatch = Mock()
    acquire = AsyncMock(return_value=True)
    release = AsyncMock()
    monkeypatch.setattr(
        "libs.domain.config.get_settings",
        lambda: SimpleNamespace(database_url="sqlite+aiosqlite://", redis_url="redis://localhost:6379/0"),
    )
    monkeypatch.setattr("libs.domain.db.base.get_session_factory", lambda _url: (lambda: SessionContext(db_session)))
    monkeypatch.setattr("libs.registry.service.AgentRegistryService", FakeRegistry)
    monkeypatch.setattr("libs.runtime.llm_service.LLMService", lambda settings: SimpleNamespace(settings=settings))
    monkeypatch.setattr("libs.engine.executor.SequentialExecutor", FakeExecutor)
    monkeypatch.setattr(step_tasks, "_dispatch_run_execution", dispatch)
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.acquire", acquire)
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.release", release)
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.reset_starvation_counter", AsyncMock())
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.close", AsyncMock())

    result = await step_tasks._execute_run("run-graph")

    assert result == {
        "run_id": "run-graph",
        "status": "running",
        "current_node_id": "end-1",
        "queued_followup": True,
    }
    dispatch.assert_called_once_with("run-graph", queue_name="default")


@pytest.mark.asyncio
async def test_execute_run_defers_when_bucket_limit_is_reached(db_session, monkeypatch):
    run = RunModel(
        id="run-bucket",
        user_task="Build feature",
        status=RunStatus.READY,
        config={
            "queue_policy": {
                "queue": "high",
                "bucket": "program-1",
                "concurrency_limit": 1,
                "requeue_delay_seconds": 9,
            }
        },
    )
    db_session.add(run)
    await db_session.commit()

    class SessionContext:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr("libs.domain.config.get_settings", lambda: SimpleNamespace(database_url="sqlite+aiosqlite://", redis_url="redis://localhost:6379/0"))
    monkeypatch.setattr("libs.domain.db.base.get_session_factory", lambda _url: (lambda: SessionContext(db_session)))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.acquire", AsyncMock(return_value=False))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.increment_starvation_counter", AsyncMock(return_value=1))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.close", AsyncMock())

    release = AsyncMock()
    dispatch = Mock()
    executor = Mock()
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.release", release)
    monkeypatch.setattr(step_tasks, "_dispatch_run_execution", dispatch)
    monkeypatch.setattr("libs.engine.executor.SequentialExecutor", executor)

    result = await step_tasks._execute_run("run-bucket")

    assert result == {
        "run_id": "run-bucket",
        "status": "ready",
        "current_node_id": None,
        "queued_followup": True,
        "deferred": True,
        "bucket": "program-1",
    }
    dispatch.assert_called_once_with("run-bucket", queue_name="high", countdown=9)
    executor.assert_not_called()
    release.assert_not_awaited()


@pytest.mark.asyncio
async def test_bucket_starvation_fails_run_on_policy_fail(db_session, monkeypatch):
    """When on_bucket_starvation='fail' and retries exhausted, run transitions to failed."""
    run = RunModel(
        id="run-starve-fail",
        user_task="Task",
        status=RunStatus.READY,
        config={
            "queue_policy": {
                "queue": "default",
                "bucket": "b-1",
                "concurrency_limit": 1,
                "max_bucket_retries": 3,
                "on_bucket_starvation": "fail",
            }
        },
    )
    db_session.add(run)
    await db_session.commit()

    class SessionContext:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr("libs.domain.config.get_settings", lambda: SimpleNamespace(database_url="sqlite+aiosqlite://", redis_url="redis://localhost:6379/0"))
    monkeypatch.setattr("libs.domain.db.base.get_session_factory", lambda _url: (lambda: SessionContext(db_session)))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.acquire", AsyncMock(return_value=False))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.increment_starvation_counter", AsyncMock(return_value=3))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.reset_starvation_counter", AsyncMock())
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.close", AsyncMock())

    dispatch = Mock()
    monkeypatch.setattr(step_tasks, "_dispatch_run_execution", dispatch)

    result = await step_tasks._execute_run("run-starve-fail")

    assert result["status"] == "failed"
    assert result["bucket_starvation"] is True
    dispatch.assert_not_called()

    await db_session.refresh(run)
    assert str(run.status) == "failed"
    assert "bucket_starvation" in (run.error or "")


@pytest.mark.asyncio
async def test_bucket_starvation_replan_sets_flag_in_config(db_session, monkeypatch):
    """When on_bucket_starvation='replan', __starvation_replan__ flag is set in config."""
    run = RunModel(
        id="run-starve-replan",
        user_task="Task",
        status=RunStatus.READY,
        config={
            "queue_policy": {
                "queue": "default",
                "bucket": "b-2",
                "concurrency_limit": 1,
                "max_bucket_retries": 5,
                "on_bucket_starvation": "replan",
            }
        },
    )
    db_session.add(run)
    await db_session.commit()

    class SessionContext:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr("libs.domain.config.get_settings", lambda: SimpleNamespace(database_url="sqlite+aiosqlite://", redis_url="redis://localhost:6379/0"))
    monkeypatch.setattr("libs.domain.db.base.get_session_factory", lambda _url: (lambda: SessionContext(db_session)))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.acquire", AsyncMock(return_value=False))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.increment_starvation_counter", AsyncMock(return_value=5))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.reset_starvation_counter", AsyncMock())
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.close", AsyncMock())

    dispatch = Mock()
    monkeypatch.setattr(step_tasks, "_dispatch_run_execution", dispatch)

    result = await step_tasks._execute_run("run-starve-replan")

    assert result["status"] == "failed"
    assert result["bucket_starvation"] is True
    dispatch.assert_not_called()

    await db_session.refresh(run)
    assert str(run.status) == "failed"
    config = run.config if isinstance(run.config, dict) else {}
    assert config.get("__starvation_replan__") is True


@pytest.mark.asyncio
async def test_bucket_starvation_wait_keeps_requeuing(db_session, monkeypatch):
    """When on_bucket_starvation='wait' (default), keeps requeuing even after many attempts."""
    run = RunModel(
        id="run-starve-wait",
        user_task="Task",
        status=RunStatus.READY,
        config={
            "queue_policy": {
                "queue": "default",
                "bucket": "b-3",
                "concurrency_limit": 1,
                "requeue_delay_seconds": 5,
                "on_bucket_starvation": "wait",
            }
        },
    )
    db_session.add(run)
    await db_session.commit()

    class SessionContext:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr("libs.domain.config.get_settings", lambda: SimpleNamespace(database_url="sqlite+aiosqlite://", redis_url="redis://localhost:6379/0"))
    monkeypatch.setattr("libs.domain.db.base.get_session_factory", lambda _url: (lambda: SessionContext(db_session)))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.acquire", AsyncMock(return_value=False))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.increment_starvation_counter", AsyncMock(return_value=999))
    monkeypatch.setattr("libs.runtime.queue_policy.RedisConcurrencyBucketManager.close", AsyncMock())

    dispatch = Mock()
    monkeypatch.setattr(step_tasks, "_dispatch_run_execution", dispatch)

    result = await step_tasks._execute_run("run-starve-wait")

    assert result["deferred"] is True
    assert result["status"] == "ready"
    dispatch.assert_called_once()
