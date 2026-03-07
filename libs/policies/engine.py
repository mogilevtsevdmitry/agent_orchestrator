"""Policy engine for governance and security enforcement."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PolicyResult:
    allowed: bool
    violations: list[str] = field(default_factory=list)


class PolicyRule:
    """Base class for policy rules."""

    def check(self, context: dict[str, Any]) -> PolicyResult:
        return PolicyResult(allowed=True)


class SpendLimitPolicy(PolicyRule):
    """Enforce token/cost limits per step."""

    def __init__(self, max_tokens: int = 0, max_cost: float = 0.0) -> None:
        self.max_tokens = max_tokens
        self.max_cost = max_cost

    def check(self, context: dict[str, Any]) -> PolicyResult:
        violations = []
        tokens = context.get("tokens_out", 0)
        cost = context.get("cost", 0.0)

        if self.max_tokens and tokens > self.max_tokens:
            violations.append(f"Token limit exceeded: {tokens} > {self.max_tokens}")
        if self.max_cost and cost > self.max_cost:
            violations.append(f"Cost limit exceeded: {cost} > {self.max_cost}")

        return PolicyResult(allowed=len(violations) == 0, violations=violations)


class ToolGrantPolicy(PolicyRule):
    """Enforce tool access restrictions."""

    def __init__(self, allowed_tools: list[str]) -> None:
        self.allowed_tools = set(allowed_tools)

    def check(self, context: dict[str, Any]) -> PolicyResult:
        requested = context.get("tool", "")
        if not requested:
            return PolicyResult(allowed=True)

        if requested not in self.allowed_tools:
            return PolicyResult(
                allowed=False,
                violations=[f"Tool '{requested}' not granted. Allowed: {sorted(self.allowed_tools)}"],
            )
        return PolicyResult(allowed=True)


class FileAccessPolicy(PolicyRule):
    """Enforce file path restrictions."""

    def __init__(self, allowed_paths: list[str]) -> None:
        self.allowed_paths = allowed_paths

    def check(self, context: dict[str, Any]) -> PolicyResult:
        path = context.get("file_path", "")
        if not path:
            return PolicyResult(allowed=True)

        for allowed in self.allowed_paths:
            if path.startswith(allowed):
                return PolicyResult(allowed=True)

        return PolicyResult(
            allowed=False,
            violations=[f"File access denied: '{path}' not in allowed paths"],
        )


class PolicyEngine:
    """Evaluates a collection of policy rules."""

    def __init__(self) -> None:
        self._rules: list[PolicyRule] = []

    def add_rule(self, rule: PolicyRule) -> None:
        self._rules.append(rule)

    def pre_check(self, context: dict[str, Any]) -> PolicyResult:
        """Run all policy checks before step execution."""
        all_violations: list[str] = []
        for rule in self._rules:
            result = rule.check(context)
            all_violations.extend(result.violations)

        return PolicyResult(allowed=len(all_violations) == 0, violations=all_violations)

    def post_check(self, context: dict[str, Any]) -> PolicyResult:
        """Run all policy checks after step execution."""
        return self.pre_check(context)
