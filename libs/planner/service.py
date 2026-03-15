"""Planner service — decomposes user tasks into pipelines."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from libs.domain.enums import DecisionType, RiskLevel
from libs.domain.schemas import AgentSchema
from libs.planner.prompts import PLANNER_SYSTEM_PROMPT
from libs.planner.validator import PipelineValidationError, PipelineValidator
from libs.runtime.llm_models import LLMMessage
from libs.runtime.llm_service import LLMService

if TYPE_CHECKING:
    from libs.observability.decisions import DecisionEmitter


class PlannerService:
    """Decomposes user tasks into executable pipelines using LLM."""

    def __init__(
        self,
        llm_service: LLMService,
        validator: PipelineValidator | None = None,
    ) -> None:
        self.llm = llm_service
        self.validator = validator or PipelineValidator()

    async def plan(
        self,
        user_task: str,
        agents: dict[str, AgentSchema],
        model: str = "gpt-4o-mini",
        decision_emitter: DecisionEmitter | None = None,
    ) -> dict[str, Any]:
        """Generate a pipeline plan for the given task."""
        # Build agent descriptions for the prompt
        agents_description = self._describe_agents(agents)

        messages = [
            LLMMessage(role="system", content=PLANNER_SYSTEM_PROMPT),
            LLMMessage(
                role="user",
                content=f"Available agents:\n{agents_description}\n\nTask: {user_task}",
            ),
        ]

        if decision_emitter:
            decision_emitter.emit(
                DecisionType.TASK_INTERPRETATION,
                summary=f"Interpreting task: {user_task[:100]}",
                reasoning=f"Decomposing user task into executable pipeline using {len(agents)} available agents",
                context={"agent_count": len(agents), "model": model},
                risk_level=RiskLevel.LOW,
            )

        response = await self.llm.complete(
            messages=messages,
            model=model,
            temperature=0.2,
            max_tokens=2048,
        )

        plan = self._parse_plan(response.content)

        # Validate
        errors = self.validator.validate(plan, agents)
        if errors:
            raise PipelineValidationError(errors)

        if decision_emitter:
            nodes = plan.get("nodes", plan.get("steps", []))
            agent_names = [n.get("agent_name", "") for n in nodes if isinstance(n, dict)]
            decision_emitter.emit(
                DecisionType.PIPELINE_GENERATION,
                summary=f"Generated pipeline with {len(nodes)} steps",
                reasoning=f"Task decomposed into {len(nodes)} sequential steps using agents: {', '.join(agent_names)}",
                context={"step_count": len(nodes), "agents_used": agent_names},
                confidence=0.85,
                risk_level=RiskLevel.LOW,
            )

        return plan

    @staticmethod
    def _describe_agents(agents: dict[str, AgentSchema]) -> str:
        lines = []
        for name, agent in agents.items():
            caps = ", ".join(agent.capabilities)
            lines.append(f"- {name}: capabilities=[{caps}], model={agent.model_profile.model_name}")
        return "\n".join(lines)

    @staticmethod
    def _parse_plan(content: str) -> dict[str, Any]:
        """Parse JSON plan from LLM response."""
        # Try to extract JSON from markdown code blocks
        if "```json" in content:
            start = content.index("```json") + 7
            end = content.index("```", start)
            content = content[start:end].strip()
        elif "```" in content:
            start = content.index("```") + 3
            end = content.index("```", start)
            content = content[start:end].strip()

        return json.loads(content)
