"""Step output evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EvaluationResult:
    contract_valid: bool = True
    contract_errors: list[str] = field(default_factory=list)
    format_valid: bool = True
    format_errors: list[str] = field(default_factory=list)
    semantic_score: float = 0.0
    overall_score: float = 0.0

    def compute_overall(self) -> float:
        """Compute weighted overall score (0-10)."""
        contract_score = 10.0 if self.contract_valid else 0.0
        format_score = 10.0 if self.format_valid else 5.0
        # Weights: contract 30%, format 20%, semantic 50%
        self.overall_score = contract_score * 0.3 + format_score * 0.2 + self.semantic_score * 0.5
        return self.overall_score


class StepEvaluator:
    """Evaluates step output quality."""

    def evaluate(
        self,
        output: str,
        contract_errors: list[str] | None = None,
    ) -> EvaluationResult:
        """Evaluate step output without LLM (basic checks)."""
        result = EvaluationResult()

        # Contract validation
        if contract_errors:
            result.contract_valid = False
            result.contract_errors = contract_errors

        # Basic format checks
        if not output or not output.strip():
            result.format_valid = False
            result.format_errors.append("Empty output")

        # Heuristic semantic score based on output length/quality
        if output:
            length = len(output.strip())
            if length < 10:
                result.semantic_score = 3.0
            elif length < 100:
                result.semantic_score = 6.0
            else:
                result.semantic_score = 8.0
        else:
            result.semantic_score = 0.0

        result.compute_overall()
        return result


class QualityTracker:
    """Tracks rolling quality scores for agents."""

    def __init__(self) -> None:
        self._scores: dict[str, list[float]] = {}

    def record(self, agent_name: str, score: float) -> None:
        if agent_name not in self._scores:
            self._scores[agent_name] = []
        self._scores[agent_name].append(score)
        # Keep last 100 scores
        if len(self._scores[agent_name]) > 100:
            self._scores[agent_name] = self._scores[agent_name][-100:]

    def get_average(self, agent_name: str) -> float:
        scores = self._scores.get(agent_name, [])
        if not scores:
            return 0.0
        return sum(scores) / len(scores)

    def get_all_averages(self) -> dict[str, float]:
        return {name: self.get_average(name) for name in self._scores}
