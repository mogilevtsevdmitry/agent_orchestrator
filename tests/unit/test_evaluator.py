"""Tests for step evaluator and quality tracker."""

from libs.observability.evaluator import QualityTracker, StepEvaluator


class TestStepEvaluator:
    def setup_method(self) -> None:
        self.evaluator = StepEvaluator()

    def test_good_output(self) -> None:
        result = self.evaluator.evaluate("This is a comprehensive response with detailed content " * 5)
        assert result.contract_valid is True
        assert result.format_valid is True
        assert result.semantic_score >= 8.0
        assert result.overall_score > 0

    def test_empty_output(self) -> None:
        result = self.evaluator.evaluate("")
        assert result.format_valid is False
        assert result.semantic_score == 0.0

    def test_short_output(self) -> None:
        result = self.evaluator.evaluate("ok")
        assert result.semantic_score == 3.0

    def test_contract_errors(self) -> None:
        result = self.evaluator.evaluate("output", contract_errors=["missing field"])
        assert result.contract_valid is False
        assert result.contract_errors == ["missing field"]
        assert result.overall_score < 8.0


class TestQualityTracker:
    def test_record_and_average(self) -> None:
        tracker = QualityTracker()
        tracker.record("dev", 8.0)
        tracker.record("dev", 6.0)
        assert tracker.get_average("dev") == 7.0

    def test_unknown_agent(self) -> None:
        tracker = QualityTracker()
        assert tracker.get_average("unknown") == 0.0

    def test_get_all_averages(self) -> None:
        tracker = QualityTracker()
        tracker.record("dev", 8.0)
        tracker.record("reviewer", 7.0)
        avgs = tracker.get_all_averages()
        assert avgs["dev"] == 8.0
        assert avgs["reviewer"] == 7.0

    def test_rolling_window(self) -> None:
        tracker = QualityTracker()
        for i in range(150):
            tracker.record("dev", float(i))
        # Should keep only last 100
        avg = tracker.get_average("dev")
        # Last 100 values are 50-149, average = 99.5
        assert avg == 99.5
