"""Tests for domain models and enums."""

import pytest
from pydantic import ValidationError

from libs.domain.enums import EventType, RunStatus, StepStatus, StepType
from libs.domain.schemas import (
    AgentSchema,
    ArtifactSchema,
    EventSchema,
    LedgerEventSchema,
    ModelProfile,
    PipelineNode,
    PipelineSchema,
    RunSchema,
    StepSchema,
)


class TestEnums:
    def test_run_status_values(self) -> None:
        assert RunStatus.CREATED == "created"
        assert RunStatus.RUNNING == "running"
        assert RunStatus.NEEDS_CLARIFICATION == "needs_clarification"
        assert RunStatus.COMPLETED == "completed"
        assert RunStatus.FAILED == "failed"
        assert RunStatus.PAUSED == "paused"

    def test_step_status_values(self) -> None:
        assert StepStatus.PENDING == "pending"
        assert StepStatus.READY == "ready"
        assert StepStatus.RUNNING == "running"
        assert StepStatus.COMPLETED == "completed"

    def test_step_type_values(self) -> None:
        assert StepType.AGENT_STEP == "agent_step"
        assert StepType.APPROVAL_GATE == "approval_gate"

    def test_event_type_values(self) -> None:
        assert EventType.RUN_CREATED == "run_created"
        assert EventType.STEP_COMPLETED == "step_completed"


class TestAgentSchema:
    def test_create_agent(self) -> None:
        agent = AgentSchema(name="developer", capabilities=["coding", "testing"])
        assert agent.name == "developer"
        assert agent.capabilities == ["coding", "testing"]
        assert agent.id  # auto-generated
        assert agent.version == "0.0.1"

    def test_agent_with_model_profile(self) -> None:
        profile = ModelProfile(model_name="claude-sonnet", temperature=0.5, max_tokens=8192)
        agent = AgentSchema(name="writer", model_profile=profile)
        assert agent.model_profile.model_name == "claude-sonnet"
        assert agent.model_profile.temperature == 0.5

    def test_agent_defaults(self) -> None:
        agent = AgentSchema(name="test")
        assert agent.description == ""
        assert agent.tool_grants == []
        assert agent.policies == {}
        assert agent.quality_score == 0.0


class TestRunSchema:
    def test_create_run(self) -> None:
        run = RunSchema(user_task="Write hello world")
        assert run.user_task == "Write hello world"
        assert run.status == RunStatus.CREATED
        assert run.id
        assert run.pipeline is None

    def test_run_with_config(self) -> None:
        run = RunSchema(user_task="task", config={"budget": 5.0})
        assert run.config["budget"] == 5.0


class TestStepSchema:
    def test_create_step(self) -> None:
        step = StepSchema(run_id="run-1", instruction="Code the feature")
        assert step.run_id == "run-1"
        assert step.status == StepStatus.PENDING
        assert step.step_type == StepType.AGENT_STEP
        assert step.retry_count == 0

    def test_step_with_dependencies(self) -> None:
        step = StepSchema(run_id="run-1", dependencies=["step-a", "step-b"])
        assert len(step.dependencies) == 2

    def test_step_requires_run_id(self) -> None:
        with pytest.raises(ValidationError):
            StepSchema()  # type: ignore[call-arg]


class TestPipelineSchema:
    def test_create_pipeline(self) -> None:
        nodes = [
            PipelineNode(agent_name="developer", instruction="Write code"),
            PipelineNode(agent_name="reviewer", instruction="Review code", dependencies=["step-1"]),
        ]
        pipeline = PipelineSchema(name="dev-pipeline", nodes=nodes)
        assert len(pipeline.nodes) == 2
        assert pipeline.nodes[0].agent_name == "developer"

    def test_pipeline_node_types(self) -> None:
        gate = PipelineNode(step_type=StepType.APPROVAL_GATE, instruction="Approve deploy")
        assert gate.step_type == StepType.APPROVAL_GATE


class TestArtifactSchema:
    def test_create_artifact(self) -> None:
        artifact = ArtifactSchema(
            step_id="step-1",
            run_id="run-1",
            path="/artifacts/run-1/output.py",
            checksum="abc123",
            mime_type="text/x-python",
            size_bytes=1024,
        )
        assert artifact.path == "/artifacts/run-1/output.py"
        assert artifact.size_bytes == 1024


class TestLedgerEventSchema:
    def test_create_ledger_event(self) -> None:
        event = LedgerEventSchema(
            run_id="run-1",
            step_id="step-1",
            tokens_in=500,
            tokens_out=200,
            cost=0.0035,
            provider="openai",
            model="gpt-4o-mini",
        )
        assert event.tokens_in == 500
        assert event.cost == 0.0035


class TestEventSchema:
    def test_create_event(self) -> None:
        event = EventSchema(
            event_type=EventType.RUN_CREATED,
            run_id="run-1",
            payload={"user_task": "hello"},
        )
        assert event.event_type == EventType.RUN_CREATED
        assert event.payload["user_task"] == "hello"
        assert event.timestamp
