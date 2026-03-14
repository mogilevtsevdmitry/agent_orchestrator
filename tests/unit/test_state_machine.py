"""Tests for Run and Step state machines."""

import pytest

from libs.domain.enums import RunStatus, StepStatus
from libs.engine.exceptions import InvalidTransitionError
from libs.engine.state_machine import RunStateMachine, StepStateMachine


class TestRunStateMachine:
    def test_valid_transitions(self) -> None:
        valid = [
            (RunStatus.CREATED, RunStatus.PLANNING),
            (RunStatus.CREATED, RunStatus.READY),
            (RunStatus.PLANNING, RunStatus.READY),
            (RunStatus.PLANNING, RunStatus.FAILED),
            (RunStatus.READY, RunStatus.RUNNING),
            (RunStatus.RUNNING, RunStatus.COMPLETED),
            (RunStatus.RUNNING, RunStatus.FAILED),
            (RunStatus.RUNNING, RunStatus.PAUSED),
            (RunStatus.RUNNING, RunStatus.NEEDS_CLARIFICATION),
            (RunStatus.PAUSED, RunStatus.RUNNING),
            (RunStatus.PAUSED, RunStatus.FAILED),
            (RunStatus.NEEDS_CLARIFICATION, RunStatus.RUNNING),
            (RunStatus.RUNNING, RunStatus.CANCELLED),
        ]
        for current, target in valid:
            RunStateMachine.validate_transition(current, target)  # no exception

    def test_invalid_transitions(self) -> None:
        invalid = [
            (RunStatus.CREATED, RunStatus.COMPLETED),
            (RunStatus.CREATED, RunStatus.RUNNING),
            (RunStatus.COMPLETED, RunStatus.RUNNING),
            (RunStatus.CANCELLED, RunStatus.RUNNING),
            (RunStatus.READY, RunStatus.COMPLETED),
        ]
        for current, target in invalid:
            with pytest.raises(InvalidTransitionError):
                RunStateMachine.validate_transition(current, target)

    def test_can_transition(self) -> None:
        assert RunStateMachine.can_transition(RunStatus.RUNNING, RunStatus.COMPLETED) is True
        assert RunStateMachine.can_transition(RunStatus.CREATED, RunStatus.COMPLETED) is False


class TestStepStateMachine:
    def test_valid_transitions(self) -> None:
        valid = [
            (StepStatus.PENDING, StepStatus.READY),
            (StepStatus.READY, StepStatus.RUNNING),
            (StepStatus.RUNNING, StepStatus.COMPLETED),
            (StepStatus.RUNNING, StepStatus.FAILED),
            (StepStatus.RUNNING, StepStatus.PAUSED),
            (StepStatus.PAUSED, StepStatus.RUNNING),
            (StepStatus.FAILED, StepStatus.READY),
        ]
        for current, target in valid:
            StepStateMachine.validate_transition(current, target)

    def test_invalid_transitions(self) -> None:
        invalid = [
            (StepStatus.PENDING, StepStatus.RUNNING),
            (StepStatus.PENDING, StepStatus.COMPLETED),
            (StepStatus.COMPLETED, StepStatus.RUNNING),
            (StepStatus.READY, StepStatus.COMPLETED),
        ]
        for current, target in invalid:
            with pytest.raises(InvalidTransitionError):
                StepStateMachine.validate_transition(current, target)

    def test_error_message(self) -> None:
        with pytest.raises(InvalidTransitionError, match="pending → completed"):
            StepStateMachine.validate_transition(StepStatus.PENDING, StepStatus.COMPLETED)
