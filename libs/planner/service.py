"""Planner service — decomposes user tasks into pipelines."""

from __future__ import annotations

import json
from typing import Any

from libs.domain.schemas import AgentSchema
from libs.planner.prompts import PLANNER_SYSTEM_PROMPT
from libs.planner.validator import PipelineValidationError, PipelineValidator
from libs.runtime.llm_models import LLMMessage
from libs.runtime.llm_service import LLMService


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
