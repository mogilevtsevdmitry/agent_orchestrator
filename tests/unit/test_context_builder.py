"""Unit tests for ContextBuilder."""

from __future__ import annotations

from pathlib import Path

from libs.domain.schemas import AgentSchema, ModelProfile, StepSchema
from libs.engine.context_builder import ContextBuilder


def _make_agent(*, system_prompt: str = "", root_path: str = "") -> AgentSchema:
    return AgentSchema(
        name="agent",
        model_profile=ModelProfile(),
        system_prompt=system_prompt,
        root_path=root_path,
    )


def test_uses_db_system_prompt_first(tmp_path: Path) -> None:
    agent_dir = tmp_path / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    (agent_dir / "system_prompt.md").write_text("Prompt from file")

    agent = _make_agent(system_prompt="Prompt from db", root_path=str(agent_dir))
    step = StepSchema(run_id="run-1", instruction="Do task")

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])
    assert messages[0].role == "system"
    assert messages[0].content == "Prompt from db"


def test_falls_back_to_file_system_prompt(tmp_path: Path) -> None:
    agent_dir = tmp_path / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    (agent_dir / "system_prompt.md").write_text("Prompt from file")

    agent = _make_agent(system_prompt="", root_path=str(agent_dir))
    step = StepSchema(run_id="run-1", instruction="Do task")

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])
    assert messages[0].role == "system"
    assert messages[0].content == "Prompt from file"
