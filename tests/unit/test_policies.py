"""Tests for policy engine."""

from libs.policies.engine import (
    FileAccessPolicy,
    PolicyEngine,
    SpendLimitPolicy,
    ToolGrantPolicy,
)


class TestSpendLimitPolicy:
    def test_within_limits(self) -> None:
        policy = SpendLimitPolicy(max_tokens=5000, max_cost=1.0)
        result = policy.check({"tokens_out": 3000, "cost": 0.5})
        assert result.allowed is True

    def test_exceeds_tokens(self) -> None:
        policy = SpendLimitPolicy(max_tokens=5000)
        result = policy.check({"tokens_out": 6000})
        assert result.allowed is False
        assert "Token limit" in result.violations[0]

    def test_exceeds_cost(self) -> None:
        policy = SpendLimitPolicy(max_cost=1.0)
        result = policy.check({"cost": 1.5})
        assert result.allowed is False
        assert "Cost limit" in result.violations[0]

    def test_no_limits_set(self) -> None:
        policy = SpendLimitPolicy()
        result = policy.check({"tokens_out": 99999, "cost": 999.0})
        assert result.allowed is True


class TestToolGrantPolicy:
    def test_allowed_tool(self) -> None:
        policy = ToolGrantPolicy(["file_read", "file_write"])
        result = policy.check({"tool": "file_read"})
        assert result.allowed is True

    def test_denied_tool(self) -> None:
        policy = ToolGrantPolicy(["file_read"])
        result = policy.check({"tool": "shell_execute"})
        assert result.allowed is False
        assert "not granted" in result.violations[0]

    def test_no_tool_requested(self) -> None:
        policy = ToolGrantPolicy(["file_read"])
        result = policy.check({})
        assert result.allowed is True


class TestFileAccessPolicy:
    def test_allowed_path(self) -> None:
        policy = FileAccessPolicy(["workspace/", "/tmp/"])
        result = policy.check({"file_path": "workspace/output.py"})
        assert result.allowed is True

    def test_denied_path(self) -> None:
        policy = FileAccessPolicy(["workspace/"])
        result = policy.check({"file_path": "/etc/passwd"})
        assert result.allowed is False

    def test_no_path(self) -> None:
        policy = FileAccessPolicy(["workspace/"])
        result = policy.check({})
        assert result.allowed is True


class TestPolicyEngine:
    def test_all_pass(self) -> None:
        engine = PolicyEngine()
        engine.add_rule(SpendLimitPolicy(max_tokens=5000))
        engine.add_rule(ToolGrantPolicy(["file_read"]))

        result = engine.pre_check({"tokens_out": 1000, "tool": "file_read"})
        assert result.allowed is True
        assert result.violations == []

    def test_one_fails(self) -> None:
        engine = PolicyEngine()
        engine.add_rule(SpendLimitPolicy(max_tokens=5000))
        engine.add_rule(ToolGrantPolicy(["file_read"]))

        result = engine.pre_check({"tokens_out": 6000, "tool": "file_read"})
        assert result.allowed is False
        assert len(result.violations) == 1

    def test_multiple_failures(self) -> None:
        engine = PolicyEngine()
        engine.add_rule(SpendLimitPolicy(max_tokens=5000))
        engine.add_rule(ToolGrantPolicy(["file_read"]))

        result = engine.pre_check({"tokens_out": 6000, "tool": "shell_execute"})
        assert result.allowed is False
        assert len(result.violations) == 2
