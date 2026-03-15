"""Decision trace system for explainable orchestration."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from libs.domain.enums import AutonomyMode, DecisionType, RiskLevel
from libs.domain.schemas import DecisionTraceSchema


class DecisionEmitter:
    """Collects decision traces during execution for later persistence."""

    def __init__(
        self,
        run_id: str,
        autonomy_mode: AutonomyMode = AutonomyMode.ASSISTED,
    ) -> None:
        self._run_id = run_id
        self._autonomy_mode = autonomy_mode
        self._decisions: list[DecisionTraceSchema] = []

    def emit(
        self,
        decision_type: DecisionType,
        summary: str,
        reasoning: str,
        *,
        step_id: str | None = None,
        alternatives: list[dict[str, Any]] | None = None,
        confidence: float | None = None,
        risk_level: RiskLevel | None = None,
        context: dict[str, Any] | None = None,
    ) -> DecisionTraceSchema:
        decision = DecisionTraceSchema(
            run_id=self._run_id,
            step_id=step_id,
            decision_type=decision_type,
            summary=summary,
            reasoning=reasoning,
            alternatives=alternatives or [],
            confidence=confidence,
            risk_level=risk_level,
            context=context or {},
            autonomy_mode=self._autonomy_mode,
            created_at=datetime.now(UTC),
        )
        self._decisions.append(decision)
        return decision

    @property
    def decisions(self) -> list[DecisionTraceSchema]:
        return list(self._decisions)

    def clear(self) -> None:
        self._decisions.clear()
