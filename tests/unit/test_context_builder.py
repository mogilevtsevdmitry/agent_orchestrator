"""Unit tests for ContextBuilder."""

from __future__ import annotations

from libs.domain.schemas import AgentSchema, ModelProfile, StepSchema
from libs.engine.context_builder import ContextBuilder


def _make_agent(
    *,
    name: str = "agent",
    role: str = "",
    system_prompt: str = "",
    root_path: str = "",
    tool_grants: list[str] | None = None,
) -> AgentSchema:
    return AgentSchema(
        name=name,
        role=role,
        model_profile=ModelProfile(),
        system_prompt=system_prompt,
        root_path=root_path,
        tool_grants=tool_grants or [],
    )


def test_uses_db_system_prompt_first(tmp_path) -> None:
    agent_dir = tmp_path / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    (agent_dir / "system_prompt.md").write_text("Prompt from file")

    agent = _make_agent(system_prompt="Prompt from db", root_path=str(agent_dir))
    step = StepSchema(run_id="run-1", instruction="Do task")

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])
    assert messages[0].role == "system"
    assert messages[0].content == "Prompt from db"


def test_falls_back_to_file_system_prompt(tmp_path) -> None:
    agent_dir = tmp_path / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    (agent_dir / "system_prompt.md").write_text("Prompt from file")

    agent = _make_agent(system_prompt="", root_path=str(agent_dir))
    step = StepSchema(run_id="run-1", instruction="Do task")

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])
    assert messages[0].role == "system"
    assert messages[0].content == "Prompt from file"


def test_includes_action_contract_when_tool_grants_present() -> None:
    agent = _make_agent(tool_grants=["github.pr.create", "github.repo.read"])
    step = StepSchema(run_id="run-1", instruction="Create PR")

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])

    assert any("actions" in message.content for message in messages)
    assert any("github.pr.create" in message.content for message in messages)


def test_governance_agent_gets_strict_json_contract_without_actions() -> None:
    agent = _make_agent(name="Business Architect")
    step = StepSchema(run_id="run-1", instruction="Analyze task")

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])

    assert any("agent_result_v1" in message.content for message in messages)
    assert any("actions` must always be an empty array" in message.content for message in messages)


def test_execution_step_gets_phase_aware_implementation_contract() -> None:
    agent = _make_agent(tool_grants=["system.file_write", "system.file_read"])
    step = StepSchema(
        run_id="run-1",
        title="Реализация",
        instruction="Реализовать модуль логирования",
        input_data={"phase": "execution", "project_context": {"source_type": "local_path"}},
    )

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])

    assert any("You are already the assigned executor" in message.content for message in messages)
    assert any("prefer local project actions over GitHub repository actions" in message.content for message in messages)


def test_report_request_adds_artifact_create_contract_without_tool_grants() -> None:
    agent = _make_agent(tool_grants=[])
    step = StepSchema(
        run_id="run-1",
        title="Code Review Report",
        instruction="Проведи код-ревью и создай отчет в формате Markdown отдельным файлом.",
    )

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])

    assert any("platform.artifact.create" in message.content for message in messages)
    assert any("downloadable report/file" in message.content for message in messages)


def test_review_report_request_adds_rich_review_contract() -> None:
    agent = _make_agent(name="Code Review", tool_grants=[])
    step = StepSchema(
        run_id="run-1",
        title="Code Review Report",
        instruction="Проведи код-ревью и подготовь подробный отчет в формате Markdown.",
    )

    messages = ContextBuilder().build(agent=agent, step=step, prior_outputs=[])

    assert any("long-form report comparable to a senior staff review" in message.content for message in messages)
    assert any('"pr_summary"' in message.content for message in messages)
    assert any('"recommended_resolution"' in message.content for message in messages)
