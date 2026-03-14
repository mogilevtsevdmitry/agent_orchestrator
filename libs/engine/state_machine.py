"""State machines for Run and Step lifecycle."""

from __future__ import annotations

from libs.domain.enums import RunStatus, StepStatus
from libs.engine.exceptions import InvalidTransitionError

# ── Run transitions ──────────────────────────────────

_RUN_TRANSITIONS: dict[RunStatus, set[RunStatus]] = {
    RunStatus.CREATED: {RunStatus.PLANNING, RunStatus.READY, RunStatus.CANCELLED},
    RunStatus.PLANNING: {RunStatus.READY, RunStatus.FAILED},
    RunStatus.READY: {RunStatus.RUNNING, RunStatus.CANCELLED},
    RunStatus.RUNNING: {
        RunStatus.COMPLETED,
        RunStatus.FAILED,
        RunStatus.PAUSED,
        RunStatus.NEEDS_CLARIFICATION,
        RunStatus.CANCELLED,
    },
    RunStatus.PAUSED: {RunStatus.RUNNING, RunStatus.CANCELLED, RunStatus.FAILED},
    RunStatus.NEEDS_CLARIFICATION: {RunStatus.RUNNING, RunStatus.CANCELLED},
    RunStatus.FAILED: {RunStatus.READY},  # replay as new run via retry
    RunStatus.COMPLETED: set(),
    RunStatus.CANCELLED: set(),
}

# ── Step transitions ──────────────────────────────────

_STEP_TRANSITIONS: dict[StepStatus, set[StepStatus]] = {
    StepStatus.PENDING: {StepStatus.READY},
    StepStatus.READY: {StepStatus.RUNNING},
    StepStatus.RUNNING: {StepStatus.COMPLETED, StepStatus.FAILED, StepStatus.PAUSED},
    StepStatus.PAUSED: {StepStatus.RUNNING},
    StepStatus.FAILED: {StepStatus.READY},  # via retry policy
    StepStatus.COMPLETED: set(),
}


class RunStateMachine:
    """Enforces valid Run status transitions."""

    @staticmethod
    def validate_transition(current: RunStatus, target: RunStatus) -> None:
        allowed = _RUN_TRANSITIONS.get(current, set())
        if target not in allowed:
            raise InvalidTransitionError("Run", current, target)

    @staticmethod
    def can_transition(current: RunStatus, target: RunStatus) -> bool:
        return target in _RUN_TRANSITIONS.get(current, set())


class StepStateMachine:
    """Enforces valid Step status transitions."""

    @staticmethod
    def validate_transition(current: StepStatus, target: StepStatus) -> None:
        allowed = _STEP_TRANSITIONS.get(current, set())
        if target not in allowed:
            raise InvalidTransitionError("Step", current, target)

    @staticmethod
    def can_transition(current: StepStatus, target: StepStatus) -> bool:
        return target in _STEP_TRANSITIONS.get(current, set())
