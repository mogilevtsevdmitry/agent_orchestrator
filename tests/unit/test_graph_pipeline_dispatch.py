"""Tests for node-by-node graph pipeline dispatch."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from libs.domain.db.models import PipelineNodeExecutionModel, PipelineTransitionHistoryModel, RunModel, StepModel
from libs.domain.enums import RunStatus, StepStatus
from libs.engine.executor import SequentialExecutor


def _graph_pipeline_payload() -> dict:
    return {
        "version": "graph_v1",
        "start_node_id": "start-1",
        "nodes": [
            {"id": "start-1", "type": "start", "name": "Start", "config_json": {}},
            {
                "id": "agent-1",
                "type": "agent",
                "name": "Developer",
                "config_json": {"agent_name": "developer", "instruction_template": "Do {{task}}"},
            },
            {"id": "end-1", "type": "end", "name": "End", "config_json": {}},
        ],
        "edges": [
            {"id": "edge-1", "source_node_id": "start-1", "target_node_id": "agent-1", "transition_type": "on_success", "priority": 0},
            {"id": "edge-2", "source_node_id": "agent-1", "target_node_id": "end-1", "transition_type": "on_success", "priority": 0},
            {"id": "edge-3", "source_node_id": "agent-1", "target_node_id": "end-1", "transition_type": "on_failure", "priority": 1},
        ],
    }


@pytest.mark.asyncio
async def test_graph_pipeline_executes_one_node_per_run_dispatch(db_session, monkeypatch):
    run = RunModel(
        id="graph-run",
        user_task="build feature",
        status=RunStatus.CREATED,
        pipeline=_graph_pipeline_payload(),
        config={},
    )
    db_session.add(run)
    await db_session.commit()

    executor = SequentialExecutor(db_session, llm_service=SimpleNamespace())

    async def fake_execute_agent_step(*, run, step_model, agents, emitter, prior_outputs, budget_guard):
        step_model.status = StepStatus.COMPLETED
        step_model.started_at = datetime.now(UTC)
        step_model.completed_at = datetime.now(UTC)
        step_model.output_data = {"content": "implemented"}
        return "implemented"

    monkeypatch.setattr(executor, "_execute_agent_step", fake_execute_agent_step)

    agents = {"developer": SimpleNamespace(name="developer")}

    await executor.execute_run("graph-run", agents)
    await db_session.refresh(run)
    node_execs = list((await db_session.execute(select(PipelineNodeExecutionModel))).scalars().all())
    transitions = list((await db_session.execute(select(PipelineTransitionHistoryModel))).scalars().all())
    steps = list((await db_session.execute(select(StepModel))).scalars().all())

    assert run.status == RunStatus.RUNNING
    assert run.config["__graph_runtime__"]["current_node_id"] == "agent-1"
    assert [row.node_id for row in node_execs] == ["start-1"]
    assert len(transitions) == 1
    assert steps == []

    await executor.execute_run("graph-run", agents)
    await db_session.refresh(run)
    node_execs = list(
        (await db_session.execute(select(PipelineNodeExecutionModel).order_by(PipelineNodeExecutionModel.created_at.asc())))
        .scalars()
        .all()
    )
    steps = list((await db_session.execute(select(StepModel).order_by(StepModel.order.asc()))).scalars().all())

    assert run.status == RunStatus.RUNNING
    assert run.config["__graph_runtime__"]["current_node_id"] == "end-1"
    assert [row.node_id for row in node_execs] == ["start-1", "agent-1"]
    assert len(steps) == 1
    assert steps[0].status == StepStatus.COMPLETED

    await executor.execute_run("graph-run", agents)
    await db_session.refresh(run)
    node_execs = list(
        (await db_session.execute(select(PipelineNodeExecutionModel).order_by(PipelineNodeExecutionModel.created_at.asc())))
        .scalars()
        .all()
    )

    assert run.status == RunStatus.COMPLETED
    assert run.config["__graph_runtime__"]["current_node_id"] is None
    assert [row.node_id for row in node_execs] == ["start-1", "agent-1", "end-1"]
