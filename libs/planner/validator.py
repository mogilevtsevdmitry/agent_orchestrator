"""Pipeline validation."""

from __future__ import annotations

from typing import Any

from libs.domain.schemas import AgentSchema


class PipelineValidationError(Exception):
    """Invalid pipeline configuration."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__(f"Pipeline validation failed: {'; '.join(errors)}")


class PipelineValidator:
    """Validates planned pipelines against available agents."""

    def validate(
        self,
        plan: dict[str, Any],
        agents: dict[str, AgentSchema],
    ) -> list[str]:
        """Validate a pipeline plan. Returns list of errors (empty = valid)."""
        errors: list[str] = []

        steps = plan.get("steps", [])
        if not steps:
            errors.append("Pipeline has no steps")
            return errors

        for i, step in enumerate(steps):
            agent_name = step.get("agent_name", "")
            if not agent_name:
                errors.append(f"Step {i}: missing agent_name")
                continue

            if agent_name not in agents:
                errors.append(f"Step {i}: agent '{agent_name}' not found")
                continue

            instruction = step.get("instruction", "")
            if not instruction:
                errors.append(f"Step {i}: missing instruction")

            # Check capability match
            required = step.get("required_capabilities", [])
            agent = agents[agent_name]
            for cap in required:
                if cap not in agent.capabilities:
                    errors.append(
                        f"Step {i}: agent '{agent_name}' lacks capability '{cap}'"
                    )

        return errors
