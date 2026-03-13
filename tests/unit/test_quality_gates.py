"""Tests for runtime quality gate enforcement."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from libs.engine.executor import SequentialExecutor


def _executor() -> SequentialExecutor:
    return SequentialExecutor(AsyncMock(), AsyncMock())


def _run(config: dict) -> MagicMock:
    run = MagicMock()
    run.config = config
    return run


def _step() -> MagicMock:
    step = MagicMock()
    step.id = "step-1"
    step.instruction = "Implement feature"
    return step


def test_quality_gate_passes_when_requirements_are_met():
    executor = _executor()

    ok, status, error = executor._evaluate_quality_gate(
        run=_run(
            {
                "quality_gates": {
                    "enabled": True,
                    "profile_name": "backend-default",
                    "min_overall_score": 6.0,
                    "required_output_keys": ["summary"],
                    "min_output_chars": 40,
                }
            }
        ),
        step_model=_step(),
        step_output={"summary": "Implemented audit logging"},
        final_content="Implemented audit logging with tests and migration notes included.",
    )

    assert ok is True
    assert status == "passed"
    assert error is None


def test_quality_gate_fails_when_required_output_key_is_missing():
    executor = _executor()

    ok, status, error = executor._evaluate_quality_gate(
        run=_run(
            {
                "quality_gates": {
                    "enabled": True,
                    "profile_name": "backend-default",
                    "required_output_keys": ["summary", "test_report"],
                    "min_overall_score": 5.0,
                }
            }
        ),
        step_model=_step(),
        step_output={"summary": "Implemented audit logging"},
        final_content="Implemented audit logging with tests and migration notes included.",
    )

    assert ok is False
    assert status == "failed"
    assert error is not None
    assert "Missing required output keys" in error


def test_quality_gate_is_skipped_when_disabled():
    executor = _executor()

    ok, status, error = executor._evaluate_quality_gate(
        run=_run({"quality_gates": {"enabled": False}}),
        step_model=_step(),
        step_output={},
        final_content="short",
    )

    assert ok is True
    assert status == ""
    assert error is None
