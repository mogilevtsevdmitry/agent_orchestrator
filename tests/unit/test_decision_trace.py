"""Tests for DecisionTrace domain layer and DecisionEmitter."""

from __future__ import annotations

import pytest

from libs.domain.enums import AutonomyMode, DecisionType, RiskLevel
from libs.domain.schemas import DecisionTraceSchema
from libs.observability.decisions import DecisionEmitter


class TestDecisionEnums:
    def test_decision_type_values(self) -> None:
        assert DecisionType.TASK_INTERPRETATION == "task_interpretation"
        assert DecisionType.AGENT_SELECTION == "agent_selection"
        assert DecisionType.PIPELINE_GENERATION == "pipeline_generation"
        assert DecisionType.TOOL_SELECTION == "tool_selection"
        assert DecisionType.APPROVAL_REQUIRED == "approval_required"
        assert DecisionType.RETRY_DECISION == "retry_decision"
        assert DecisionType.REPLAN_DECISION == "replan_decision"
        assert DecisionType.COMPLETION_ASSESSMENT == "completion_assessment"

    def test_autonomy_mode_values(self) -> None:
        assert AutonomyMode.MANUAL == "manual"
        assert AutonomyMode.ASSISTED == "assisted"
        assert AutonomyMode.AUTONOMOUS == "autonomous"

    def test_risk_level_values(self) -> None:
        assert RiskLevel.LOW == "low"
        assert RiskLevel.MEDIUM == "medium"
        assert RiskLevel.HIGH == "high"
        assert RiskLevel.CRITICAL == "critical"


class TestDecisionTraceSchema:
    def test_minimal_schema(self) -> None:
        schema = DecisionTraceSchema(
            run_id="run-1",
            decision_type=DecisionType.TASK_INTERPRETATION,
            summary="Test summary",
            reasoning="Test reasoning",
        )
        assert schema.run_id == "run-1"
        assert schema.decision_type == DecisionType.TASK_INTERPRETATION
        assert schema.summary == "Test summary"
        assert schema.reasoning == "Test reasoning"
        assert schema.alternatives == []
        assert schema.confidence is None
        assert schema.risk_level is None
        assert schema.context == {}
        assert schema.autonomy_mode == AutonomyMode.ASSISTED
        assert schema.step_id is None
        assert schema.id  # auto-generated

    def test_full_schema(self) -> None:
        schema = DecisionTraceSchema(
            run_id="run-2",
            step_id="step-1",
            decision_type=DecisionType.AGENT_SELECTION,
            summary="Selected agent",
            reasoning="Best fit for task",
            alternatives=[{"agent": "other", "reason": "less capable"}],
            confidence=0.95,
            risk_level=RiskLevel.LOW,
            context={"agent_count": 3},
            autonomy_mode=AutonomyMode.AUTONOMOUS,
        )
        assert schema.step_id == "step-1"
        assert len(schema.alternatives) == 1
        assert schema.confidence == 0.95
        assert schema.risk_level == RiskLevel.LOW
        assert schema.context == {"agent_count": 3}
        assert schema.autonomy_mode == AutonomyMode.AUTONOMOUS


class TestDecisionEmitter:
    def test_emit_collects_decisions(self) -> None:
        emitter = DecisionEmitter(run_id="run-1")
        emitter.emit(
            DecisionType.TASK_INTERPRETATION,
            summary="Parsed task",
            reasoning="Extracted intent from user input",
        )
        emitter.emit(
            DecisionType.AGENT_SELECTION,
            summary="Selected dev agent",
            reasoning="Best match for coding task",
            step_id="step-1",
            confidence=0.9,
        )
        assert len(emitter.decisions) == 2
        assert emitter.decisions[0].decision_type == DecisionType.TASK_INTERPRETATION
        assert emitter.decisions[1].step_id == "step-1"
        assert emitter.decisions[1].confidence == 0.9

    def test_emit_returns_schema(self) -> None:
        emitter = DecisionEmitter(run_id="run-1")
        result = emitter.emit(
            DecisionType.COMPLETION_ASSESSMENT,
            summary="Done",
            reasoning="All steps passed",
        )
        assert isinstance(result, DecisionTraceSchema)
        assert result.run_id == "run-1"

    def test_autonomy_mode_propagated(self) -> None:
        emitter = DecisionEmitter(run_id="run-1", autonomy_mode=AutonomyMode.AUTONOMOUS)
        emitter.emit(
            DecisionType.TOOL_SELECTION,
            summary="Auto tool",
            reasoning="Auto selected",
        )
        assert emitter.decisions[0].autonomy_mode == AutonomyMode.AUTONOMOUS

    def test_clear(self) -> None:
        emitter = DecisionEmitter(run_id="run-1")
        emitter.emit(DecisionType.TASK_INTERPRETATION, summary="S", reasoning="R")
        assert len(emitter.decisions) == 1
        emitter.clear()
        assert len(emitter.decisions) == 0

    def test_decisions_returns_copy(self) -> None:
        emitter = DecisionEmitter(run_id="run-1")
        emitter.emit(DecisionType.TASK_INTERPRETATION, summary="S", reasoning="R")
        decisions = emitter.decisions
        decisions.clear()
        assert len(emitter.decisions) == 1

    def test_risk_level_and_alternatives(self) -> None:
        emitter = DecisionEmitter(run_id="run-1")
        emitter.emit(
            DecisionType.APPROVAL_REQUIRED,
            summary="Approval needed",
            reasoning="Dangerous operation",
            risk_level=RiskLevel.HIGH,
            alternatives=[
                {"action": "skip", "risk": "data loss"},
                {"action": "retry", "risk": "low"},
            ],
            context={"action_type": "file_write"},
        )
        d = emitter.decisions[0]
        assert d.risk_level == RiskLevel.HIGH
        assert len(d.alternatives) == 2
        assert d.context == {"action_type": "file_write"}


class TestDecisionTraceDB:
    @pytest.mark.asyncio
    async def test_decision_trace_model_crud(self, db_session) -> None:
        from libs.domain.db.models import DecisionTraceModel, RunModel

        run = RunModel(id="run-dt-1", user_task="Test task", status="created")
        db_session.add(run)
        await db_session.commit()

        dt = DecisionTraceModel(
            id="dt-1",
            run_id="run-dt-1",
            step_id=None,
            decision_type="task_interpretation",
            summary="Understood task",
            reasoning="Parsed user input into actionable steps",
            alternatives=[{"approach": "direct"}],
            confidence=0.85,
            risk_level="low",
            context={"tokens": 50},
            autonomy_mode="assisted",
        )
        db_session.add(dt)
        await db_session.commit()

        loaded = await db_session.get(DecisionTraceModel, "dt-1")
        assert loaded is not None
        assert loaded.run_id == "run-dt-1"
        assert loaded.decision_type == "task_interpretation"
        assert loaded.summary == "Understood task"
        assert loaded.confidence == 0.85
        assert loaded.risk_level == "low"
        assert loaded.autonomy_mode == "assisted"
        assert isinstance(loaded.alternatives, list)
        assert loaded.alternatives[0]["approach"] == "direct"
