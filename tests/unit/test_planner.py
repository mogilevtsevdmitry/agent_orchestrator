"""Tests for planner service and validator."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from libs.domain.schemas import AgentSchema, ModelProfile
from libs.planner.router import CapabilityRouter
from libs.planner.service import PlannerService
from libs.planner.validator import PipelineValidationError, PipelineValidator


def _agents() -> dict[str, AgentSchema]:
    return {
        "developer": AgentSchema(
            name="developer",
            capabilities=["coding", "testing"],
            model_profile=ModelProfile(model_name="gpt-4o-mini"),
            quality_score=8.5,
        ),
        "reviewer": AgentSchema(
            name="reviewer",
            capabilities=["review", "analysis"],
            model_profile=ModelProfile(model_name="gpt-4o-mini"),
            quality_score=7.0,
        ),
    }


class TestPipelineValidator:
    def setup_method(self) -> None:
        self.validator = PipelineValidator()
        self.agents = _agents()

    def test_valid_plan(self) -> None:
        plan = {
            "steps": [
                {"agent_name": "developer", "instruction": "Write code"},
                {"agent_name": "reviewer", "instruction": "Review code"},
            ]
        }
        errors = self.validator.validate(plan, self.agents)
        assert errors == []

    def test_empty_steps(self) -> None:
        errors = self.validator.validate({"steps": []}, self.agents)
        assert len(errors) == 1
        assert "no steps" in errors[0].lower()

    def test_unknown_agent(self) -> None:
        plan = {"steps": [{"agent_name": "unknown", "instruction": "Do work"}]}
        errors = self.validator.validate(plan, self.agents)
        assert len(errors) == 1
        assert "not found" in errors[0]

    def test_missing_instruction(self) -> None:
        plan = {"steps": [{"agent_name": "developer", "instruction": ""}]}
        errors = self.validator.validate(plan, self.agents)
        assert len(errors) == 1

    def test_capability_mismatch(self) -> None:
        plan = {
            "steps": [
                {
                    "agent_name": "developer",
                    "instruction": "Deploy app",
                    "required_capabilities": ["devops"],
                }
            ]
        }
        errors = self.validator.validate(plan, self.agents)
        assert len(errors) == 1
        assert "devops" in errors[0]


class TestCapabilityRouter:
    def setup_method(self) -> None:
        self.agents = _agents()
        self.router = CapabilityRouter(self.agents)

    def test_find_best_single_cap(self) -> None:
        agent = self.router.find_best(["coding"])
        assert agent is not None
        assert agent.name == "developer"

    def test_find_best_review(self) -> None:
        agent = self.router.find_best(["review"])
        assert agent is not None
        assert agent.name == "reviewer"

    def test_find_best_no_match(self) -> None:
        agent = self.router.find_best(["devops"])
        assert agent is None

    def test_find_best_with_fallback(self) -> None:
        agent = self.router.find_best(["devops"], fallbacks=["developer"])
        assert agent is not None
        assert agent.name == "developer"

    def test_find_all(self) -> None:
        agents = self.router.find_all("coding")
        assert len(agents) == 1
        assert agents[0].name == "developer"

    def test_higher_quality_preferred(self) -> None:
        agents = dict(self.agents)
        agents["dev2"] = AgentSchema(
            name="dev2",
            capabilities=["coding"],
            model_profile=ModelProfile(model_name="gpt-4o-mini"),
            quality_score=9.0,
        )
        router = CapabilityRouter(agents)
        best = router.find_best(["coding"])
        assert best is not None
        assert best.name == "dev2"  # higher quality_score


class TestPlannerService:
    @pytest.mark.asyncio
    async def test_plan_parses_json_response(self) -> None:
        llm = AsyncMock()
        llm.complete = AsyncMock(
            return_value=AsyncMock(
                content='{"pipeline_name": "test", "steps": [{"agent_name": "developer", "instruction": "Write code"}]}'
            )
        )

        planner = PlannerService(llm)
        plan = await planner.plan("Write hello world", _agents())

        assert plan["pipeline_name"] == "test"
        assert len(plan["steps"]) == 1

    @pytest.mark.asyncio
    async def test_plan_parses_markdown_json(self) -> None:
        llm = AsyncMock()
        llm.complete = AsyncMock(
            return_value=AsyncMock(
                content='```json\n{"pipeline_name": "test", "steps": [{"agent_name": "developer", "instruction": "Write code"}]}\n```'
            )
        )

        planner = PlannerService(llm)
        plan = await planner.plan("Write hello world", _agents())

        assert len(plan["steps"]) == 1

    @pytest.mark.asyncio
    async def test_plan_validation_error(self) -> None:
        llm = AsyncMock()
        llm.complete = AsyncMock(
            return_value=AsyncMock(
                content='{"steps": [{"agent_name": "nonexistent", "instruction": "Do work"}]}'
            )
        )

        planner = PlannerService(llm)
        with pytest.raises(PipelineValidationError):
            await planner.plan("task", _agents())
