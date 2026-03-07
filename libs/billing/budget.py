"""Budget controls for run cost management."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class BudgetAlertLevel(StrEnum):
    OK = "ok"
    WARNING = "warning"
    CRITICAL = "critical"
    EXCEEDED = "exceeded"


@dataclass
class BudgetStatus:
    budget: float
    spent: float
    remaining: float
    alert_level: BudgetAlertLevel
    percentage: float


class BudgetGuard:
    """Monitors and enforces budget limits per run."""

    def __init__(
        self,
        budget: float,
        warning_threshold: float = 0.7,
        critical_threshold: float = 0.9,
    ) -> None:
        self.budget = budget
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self._spent: float = 0.0

    def record_cost(self, cost: float) -> BudgetStatus:
        """Record a cost and return current budget status."""
        self._spent += cost
        return self.get_status()

    def get_status(self) -> BudgetStatus:
        remaining = max(0.0, self.budget - self._spent)
        percentage = self._spent / self.budget if self.budget > 0 else 0.0

        if percentage >= 1.0:
            level = BudgetAlertLevel.EXCEEDED
        elif percentage >= self.critical_threshold:
            level = BudgetAlertLevel.CRITICAL
        elif percentage >= self.warning_threshold:
            level = BudgetAlertLevel.WARNING
        else:
            level = BudgetAlertLevel.OK

        return BudgetStatus(
            budget=self.budget,
            spent=self._spent,
            remaining=remaining,
            alert_level=level,
            percentage=round(percentage * 100, 1),
        )

    def can_proceed(self) -> bool:
        """Check if spending is still within budget."""
        return self._spent < self.budget

    @property
    def spent(self) -> float:
        return self._spent
