"""Focused tests for step-level execution."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from libs.domain.db.models import RunModel, StepModel
from libs.domain.enums import EventType, RunStatus, StepStatus
from libs.domain.schemas import AgentSchema, ModelProfile
from libs.engine.executor import SequentialExecutor


def _make_agent(name: str = "developer") -> AgentSchema:
    return AgentSchema(
        name=name,
        capabilities=["coding"],
        model_profile=ModelProfile(model_name="gpt-4o-mini", temperature=0.3, max_tokens=4096),
        policies={},
        tool_grants=[],
    )


@pytest.mark.asyncio
async def test_execute_step_executes_selected_step_and_completes_run(db_session, monkeypatch):
    run = RunModel(id="run-1", user_task="Implement feature", status=RunStatus.CREATED)
    completed_step = StepModel(
        id="step-1",
        run_id="run-1",
        agent_name="developer",
        instruction="Analyze requirement",
        order=0,
        status=StepStatus.COMPLETED,
        output_data={"content": "analysis complete"},
    )
    pending_step = StepModel(
        id="step-2",
        run_id="run-1",
        agent_name="developer",
        instruction="Implement feature",
        order=1,
        status=StepStatus.PENDING,
    )
    db_session.add(run)
    db_session.add(completed_step)
    db_session.add(pending_step)
    await db_session.commit()

    executor = SequentialExecutor(db_session, AsyncMock())

    async def fake_execute_agent_step(*, step_model, emitter, **_kwargs):
        step_model.status = StepStatus.COMPLETED
        step_model.output_data = {"content": "implementation complete"}
        step_model.completed_at = datetime.now(UTC)
        emitter.emit(EventType.STEP_COMPLETED, run_id=step_model.run_id, step_id=step_model.id)
        return "implementation complete"

    monkeypatch.setattr(executor, "_execute_agent_step", fake_execute_agent_step)
    monkeypatch.setattr(executor, "_sync_external_run_state", AsyncMock())
    monkeypatch.setattr(executor, "_apply_governance_step_outcome", AsyncMock(return_value="continued"))
    monkeypatch.setattr(executor, "_apply_execution_step_outcome", AsyncMock(return_value="continued"))
    monkeypatch.setattr(executor, "_apply_validation_step_outcome", AsyncMock(return_value="continued"))

    await executor.execute_step("run-1", "step-2", {"developer": _make_agent()})

    refreshed_run = await db_session.get(RunModel, "run-1")
    refreshed_step = await db_session.get(StepModel, "step-2")
    assert refreshed_run is not None
    assert refreshed_step is not None
    assert refreshed_run.status == RunStatus.COMPLETED
    assert refreshed_step.status == StepStatus.COMPLETED
    assert refreshed_step.output_data["content"] == "implementation complete"


@pytest.mark.asyncio
async def test_execute_step_fails_when_prior_steps_are_incomplete(db_session):
    run = RunModel(id="run-1", user_task="Implement feature", status=RunStatus.CREATED)
    first_step = StepModel(
        id="step-1",
        run_id="run-1",
        agent_name="developer",
        instruction="Analyze requirement",
        order=0,
        status=StepStatus.PENDING,
    )
    second_step = StepModel(
        id="step-2",
        run_id="run-1",
        agent_name="developer",
        instruction="Implement feature",
        order=1,
        status=StepStatus.PENDING,
    )
    db_session.add(run)
    db_session.add(first_step)
    db_session.add(second_step)
    await db_session.commit()

    executor = SequentialExecutor(db_session, AsyncMock())

    await executor.execute_step("run-1", "step-2", {"developer": _make_agent()})

    refreshed_run = await db_session.get(RunModel, "run-1")
    refreshed_step = await db_session.get(StepModel, "step-2")
    assert refreshed_run is not None
    assert refreshed_step is not None
    assert refreshed_run.status == RunStatus.FAILED
    assert refreshed_run.error == "Cannot execute step while earlier steps are still incomplete"
    assert refreshed_step.status == StepStatus.PENDING
