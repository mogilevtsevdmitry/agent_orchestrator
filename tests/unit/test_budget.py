"""Tests for budget controls."""

from libs.billing.budget import BudgetAlertLevel, BudgetGuard


class TestBudgetGuard:
    def test_initial_status(self) -> None:
        guard = BudgetGuard(budget=10.0)
        status = guard.get_status()
        assert status.alert_level == BudgetAlertLevel.OK
        assert status.spent == 0.0
        assert status.remaining == 10.0
        assert guard.can_proceed()

    def test_warning_threshold(self) -> None:
        guard = BudgetGuard(budget=10.0, warning_threshold=0.7)
        guard.record_cost(7.5)
        status = guard.get_status()
        assert status.alert_level == BudgetAlertLevel.WARNING

    def test_critical_threshold(self) -> None:
        guard = BudgetGuard(budget=10.0, critical_threshold=0.9)
        guard.record_cost(9.5)
        status = guard.get_status()
        assert status.alert_level == BudgetAlertLevel.CRITICAL

    def test_exceeded(self) -> None:
        guard = BudgetGuard(budget=10.0)
        guard.record_cost(11.0)
        status = guard.get_status()
        assert status.alert_level == BudgetAlertLevel.EXCEEDED
        assert status.remaining == 0.0
        assert not guard.can_proceed()

    def test_incremental_spending(self) -> None:
        guard = BudgetGuard(budget=1.0)
        guard.record_cost(0.3)
        assert guard.can_proceed()
        guard.record_cost(0.3)
        assert guard.can_proceed()
        guard.record_cost(0.3)
        assert guard.can_proceed()
        guard.record_cost(0.2)
        assert not guard.can_proceed()
        assert abs(guard.spent - 1.1) < 1e-9

    def test_percentage(self) -> None:
        guard = BudgetGuard(budget=10.0)
        guard.record_cost(5.0)
        status = guard.get_status()
        assert status.percentage == 50.0
