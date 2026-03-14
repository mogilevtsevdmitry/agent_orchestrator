"""Tests for SequentialExecutor."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from libs.domain.enums import ApprovalStatus, EventType, RunStatus, StepStatus
from libs.engine.executor import ExecutionError, SequentialExecutor
from libs.runtime.llm_models import LLMError, LLMResponse, LLMUsage

if TYPE_CHECKING:
    from pathlib import Path


def _make_run(run_id: str = "run-1", status: str = "created", config: dict | None = None) -> MagicMock:
    run = MagicMock()
    run.id = run_id
    run.status = status
    run.config = config or {}
    run.user_task = ""
    run.workspace_id = run.config.get("workspace_id")
    run.started_at = None
    run.finished_at = None
    run.updated_at = None
    run.blocked_reason = None
    return run


def _make_step(
    step_id: str = "step-1",
    run_id: str = "run-1",
    agent_name: str = "developer",
    instruction: str = "Write hello world",
    title: str = "",
    status: str = "pending",
    order: int = 0,
) -> MagicMock:
    step = MagicMock()
    step.id = step_id
    step.run_id = run_id
    step.agent_name = agent_name
    step.instruction = instruction
    step.title = title
    step.status = status
    step.order = order
    step.output_data = None
    step.input_data = {}
    step.error = None
    step.step_type = "agent_step"
    step.started_at = None
    step.completed_at = None
    return step


def _make_agent(
    name: str = "developer",
    policies: dict | None = None,
    max_tokens: int = 4096,
    tool_grants: list[str] | None = None,
    provider_id: str | None = None,
    permission_profile_id: str | None = None,
) -> MagicMock:
    from libs.domain.schemas import AgentSchema, ModelProfile

    return AgentSchema(
        name=name,
        capabilities=["coding"],
        model_profile=ModelProfile(model_name="gpt-4o-mini", temperature=0.3, max_tokens=max_tokens),
        policies=policies or {},
        tool_grants=tool_grants or [],
        provider_id=provider_id,
        permission_profile_id=permission_profile_id,
    )


def _make_llm_response(content: str = "Hello, World!") -> LLMResponse:
    return LLMResponse(
        content=content,
        model="gpt-4o-mini",
        usage=LLMUsage(
            tokens_in=50,
            tokens_out=20,
            cost=0.001,
            provider="openai",
            model="gpt-4o-mini",
        ),
        finish_reason="stop",
    )


@pytest.fixture
def session() -> AsyncMock:
    s = AsyncMock()
    s.add = MagicMock()
    s.flush = AsyncMock()
    s.commit = AsyncMock()
    return s


@pytest.fixture
def llm_service() -> AsyncMock:
    svc = AsyncMock()
    svc.complete = AsyncMock(return_value=_make_llm_response())
    return svc


@pytest.fixture
def context_builder() -> MagicMock:
    from libs.runtime.llm_models import LLMMessage

    cb = MagicMock()
    cb.build.return_value = [LLMMessage(role="user", content="Write hello world")]
    return cb


@pytest.mark.asyncio
async def test_execute_run_single_step(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    agents = {"developer": _make_agent()}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.COMPLETED
    assert step.status == StepStatus.COMPLETED
    assert step.output_data == {"content": "Hello, World!"}
    llm_service.complete.assert_awaited_once()
    assert session.commit.await_count >= 1


@pytest.mark.asyncio
async def test_execute_run_multiple_steps(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    steps = [
        _make_step(step_id="s1", order=0, instruction="Step 1"),
        _make_step(step_id="s2", order=1, instruction="Step 2"),
        _make_step(step_id="s3", order=2, instruction="Step 3"),
    ]
    agents = {"developer": _make_agent()}

    llm_service.complete = AsyncMock(
        side_effect=[
            _make_llm_response("Result 1"),
            _make_llm_response("Result 2"),
            _make_llm_response("Result 3"),
        ]
    )

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=steps),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.COMPLETED
    for s in steps:
        assert s.status == StepStatus.COMPLETED
    assert llm_service.complete.await_count == 3
    # Context builder called for each step
    assert context_builder.build.call_count == 3


@pytest.mark.asyncio
async def test_execute_run_agent_not_found(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step(agent_name="nonexistent")
    agents = {"developer": _make_agent()}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.FAILED
    assert step.status == StepStatus.FAILED
    assert "nonexistent" in step.error


@pytest.mark.asyncio
async def test_execute_run_llm_error(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    agents = {"developer": _make_agent()}

    llm_service.complete = AsyncMock(side_effect=LLMError("API error"))

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.FAILED
    assert step.status == StepStatus.FAILED
    assert step.error == "API error"


@pytest.mark.asyncio
async def test_execute_run_unexpected_llm_exception_marked_failed(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    agents = {"developer": _make_agent()}

    llm_service.complete = AsyncMock(side_effect=RuntimeError("provider crashed"))

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.FAILED
    assert run.error == "provider crashed"
    assert step.status == StepStatus.FAILED
    assert step.error == "provider crashed"


@pytest.mark.asyncio
async def test_execute_run_caps_step_max_tokens_before_llm_call(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    agents = {"developer": _make_agent(max_tokens=150000)}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    llm_service.complete.assert_awaited_once()
    _, kwargs = llm_service.complete.await_args
    assert kwargs["max_tokens"] == 8192


@pytest.mark.asyncio
async def test_execute_run_uses_agent_provider_configuration(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    agents = {"developer": _make_agent(provider_id="provider-1")}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(
            executor,
            "_resolve_agent_llm_kwargs",
            new=AsyncMock(return_value={"api_key": "provider-secret", "api_base": "https://ai.example.com/v1", "custom_llm_provider": "openai"}),
        ),
    ):
        await executor.execute_run("run-1", agents)

    _, kwargs = llm_service.complete.await_args
    assert kwargs["api_key"] == "provider-secret"
    assert kwargs["api_base"] == "https://ai.example.com/v1"
    assert kwargs["custom_llm_provider"] == "openai"


@pytest.mark.asyncio
async def test_execute_run_not_found(
    session: AsyncMock,
    llm_service: AsyncMock,
) -> None:
    executor = SequentialExecutor(session, llm_service)

    with patch.object(executor, "_get_run", return_value=None):
        await executor.execute_run("nonexistent", {})

    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_run_saves_ledger_and_artifacts(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    agents = {"developer": _make_agent()}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    # session.add called for: LedgerEvent + Artifact + all Events
    add_calls = session.add.call_args_list
    assert len(add_calls) >= 2  # at least ledger + artifact


@pytest.mark.asyncio
async def test_execute_run_fails_on_policy_violation(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    agents = {"developer": _make_agent(policies={"max_tokens_per_step": 10})}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.FAILED
    assert step.status == StepStatus.FAILED
    assert "Token limit exceeded" in step.error


@pytest.mark.asyncio
async def test_execute_run_fails_on_budget_exceeded(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run(config={"budget_limit": 0.0005})
    step = _make_step()
    agents = {"developer": _make_agent()}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(executor, "_get_run_spent", return_value=0.0),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.FAILED
    assert step.status == StepStatus.FAILED
    assert step.error == "Run budget exceeded"


@pytest.mark.asyncio
async def test_execute_run_pauses_on_pending_approval_gate(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    step.step_type = "approval_gate"
    agents = {"developer": _make_agent()}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(executor, "_get_latest_approval", return_value=None),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.PAUSED
    assert step.status == StepStatus.PAUSED
    llm_service.complete.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_run_completes_approved_approval_gate(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step()
    step.step_type = "approval_gate"
    agents = {"developer": _make_agent()}
    approval = MagicMock(status=ApprovalStatus.APPROVED, reviewer="reviewer")

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(executor, "_get_latest_approval", return_value=approval),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.COMPLETED
    assert step.status == StepStatus.COMPLETED
    llm_service.complete.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_run_injects_knowledge_context(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run(config={"knowledge": {"enabled": True}})
    step = _make_step()
    agents = {"developer": _make_agent()}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(
            executor,
            "_retrieve_knowledge_context",
            AsyncMock(return_value={"snippets": ["knowledge snippet"], "chunk_ids": ["chunk-1"]}),
        ),
    ):
        await executor.execute_run("run-1", agents)

    assert context_builder.build.call_count == 1
    _, kwargs = context_builder.build.call_args
    assert kwargs["knowledge_snippets"] == ["knowledge snippet"]
    assert step.input_data["knowledge_chunk_ids"] == ["chunk-1"]


def test_execution_error_is_exception() -> None:
    err = ExecutionError("test")
    assert isinstance(err, Exception)
    assert str(err) == "test"


def test_resolve_graph_step_instruction_appends_global_task() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    instruction = executor._resolve_graph_step_instruction(
        run_task="create README and PR",
        instruction_template="Implement task and hand off to QA",
    )

    assert "Implement task and hand off to QA" in instruction
    assert "Context only" in instruction
    assert "create README and PR" in instruction


def test_resolve_graph_step_instruction_renders_task_placeholder() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    instruction = executor._resolve_graph_step_instruction(
        run_task="create README and PR",
        instruction_template="Do: {{task}}",
    )

    assert instruction == "Do: create README and PR"


def test_extract_agent_output_payload_parses_tests_passed_flag() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    payload = executor._extract_agent_output_payload(
        "output.tests_passed=false\nComment: insufficient data",
    )

    assert payload["tests_passed"] is False


def test_validate_governance_step_output_rejects_plain_text() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    agent = _make_agent(name="Business Architect")
    step = _make_step(agent_name="Business Architect", instruction="Analyze task")

    with pytest.raises(ExecutionError, match="strict JSON envelope"):
        executor._validate_governance_step_output(
            agent=agent,
            step_model=step,
            step_output={"content": "just text"},
            llm_content="just text",
        )


def test_validate_governance_step_output_accepts_valid_envelope() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    agent = _make_agent(name="Tech Lead")
    step = _make_step(agent_name="Tech Lead", instruction="Analyze task")
    payload = {
        "content": '{"version":"agent_result_v1"}',
        "version": "agent_result_v1",
        "agent_role": "Tech Lead",
        "status": "handoff",
        "summary": "single-agent execution is enough",
        "result": {"task_type": "implementation"},
        "decision": {"type": "handoff", "target": {"agent": "Frontend Developer", "mode": "single_agent"}},
        "actions": [],
    }

    executor._validate_governance_step_output(
        agent=agent,
        step_model=step,
        step_output=payload,
        llm_content=payload["content"],
    )


def test_validate_business_architect_handoff_accepts_tech_lead_agent_key() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    agent = _make_agent(name="Business Architect")
    step = _make_step(agent_name="Business Architect", instruction="Analyze task")
    step.input_data = {
        "available_agents": [
            {"key": "business-architect", "name": "Business Architect"},
            {"key": "tech-lead", "name": "Tech Lead"},
        ]
    }
    payload = {
        "content": '{"version":"agent_result_v1"}',
        "version": "agent_result_v1",
        "agent_role": "Business Architect",
        "status": "handoff",
        "summary": "Передаю на технический анализ",
        "result": {"task_type": "implementation"},
        "decision": {"type": "handoff", "target": {"agent_key": "tech lead", "mode": "single_agent"}},
        "actions": [],
    }

    executor._validate_governance_step_output(
        agent=agent,
        step_model=step,
        step_output=payload,
        llm_content=payload["content"],
    )


def test_extract_execution_step_definitions_prefers_pipeline_plan() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()

    step_defs = executor._extract_execution_step_definitions(
        run=run,
        envelope={
            "version": "agent_result_v1",
            "decision": {"type": "handoff", "target": {"mode": "pipeline"}},
            "result": {
                "execution_plan": [
                    {"agent": "Frontend Developer", "title": "Implement", "instruction": "Сделай код"},
                    {"agent": "QA", "title": "Verify", "instruction": "Проверь результат"},
                ]
            },
        },
        fallback_agent="Frontend Developer",
    )

    assert [item["agent_name"] for item in step_defs] == ["Frontend Developer", "QA"]
    assert step_defs[0]["instruction"] == "Сделай код"


def test_extract_execution_step_definitions_resolves_agent_key_from_run_config() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(
        config={
            "available_execution_agents": [
                {"key": "frontend-developer", "name": "Frontend Developer"},
                {"key": "qa", "name": "QA"},
            ]
        }
    )

    step_defs = executor._extract_execution_step_definitions(
        run=run,
        envelope={
            "version": "agent_result_v1",
            "decision": {"type": "handoff", "target": {"mode": "pipeline"}},
            "result": {
                "execution_plan": [
                    {"agent_key": "frontend developer", "title": "Implement", "instruction": "Сделай код"},
                    {"agent_key": "qa", "title": "Verify", "instruction": "Проверь результат"},
                ]
            },
        },
        fallback_agent="",
    )

    assert [item["agent_name"] for item in step_defs] == ["Frontend Developer", "QA"]
    assert step_defs[1]["title"] == "Verify"


def test_derive_invalid_execution_plan_reason_blocks_pipeline_without_implementation() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(config={"pre_analysis": {"requested_agent": "Frontend Developer"}})
    run.user_task = "Необходимо реализовать интеграцию SIEM в Strapi"

    reason = executor._derive_invalid_execution_plan_reason(
        run=run,
        step_defs=[
            {"agent_name": "SQL Architect"},
            {"agent_name": "Code Review"},
        ],
        requested_agent="Frontend Developer",
    )

    assert reason is not None
    assert "без шага реализации" in reason


def test_derive_invalid_execution_plan_reason_treats_architecture_step_as_non_implementation() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(config={"pre_analysis": {"requested_agent": "Senior Backend Architect"}})
    run.user_task = "Необходимо реализовать интеграцию SIEM в Strapi"

    reason = executor._derive_invalid_execution_plan_reason(
        run=run,
        step_defs=[
            {
                "agent_name": "Senior Backend Architect",
                "title": "Архитектурное проектирование",
                "instruction": "Спроектируй middleware и lifecycle hooks для Strapi.",
            },
            {
                "agent_name": "Code Review",
                "title": "Ревью реализации",
                "instruction": "Проверь качество и безопасность кода.",
            },
        ],
        requested_agent="Senior Backend Architect",
    )

    assert reason is not None
    assert "без шага реализации" in reason


def test_derive_invalid_execution_plan_reason_allows_validation_only_override() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(
        config={
            "pre_analysis": {"requested_agent": "Frontend Developer"},
            "allow_validation_without_implementation": True,
        }
    )
    run.user_task = "Проведи код-ревью и при необходимости предложи исправления."

    reason = executor._derive_invalid_execution_plan_reason(
        run=run,
        step_defs=[{"agent_name": "Code Review"}],
        requested_agent="Frontend Developer",
    )

    assert reason is None


def test_task_requires_implementation_respects_review_intent() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(config={"task_intent": "review"})
    run.user_task = "Проведи код-ревью уже реализованного модуля без изменений."

    assert executor._task_requires_implementation(run=run, requested_agent="Frontend Developer") is False


def test_classify_execution_agent_kind_treats_senior_backend_architect_as_implementation() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    assert executor._classify_execution_agent_kind("Senior Backend Architect") == "implementation"


def test_derive_governance_blocking_reason_uses_questions() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    reason = executor._derive_governance_blocking_reason(
        {
            "summary": "Недостаточно данных",
            "result": {
                "questions": [
                    "Нужно ли логировать операции refresh token?",
                    "Какие события считать критичными?",
                ]
            },
        }
    )

    assert "Нужно уточнение" in reason
    assert "refresh token" in reason


def test_extract_execution_step_definitions_preserves_run_input_context() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(
        config={
            "input_files": [
                {
                    "name": "benchmark-review-test.tsx",
                    "relative_path": "benchmark-review-test.tsx",
                    "content": "const API_KEY = 'secret';",
                }
            ],
            "project_context": {"source_type": "local_path", "working_directory": "/tmp/project"},
        }
    )
    run.user_task = "Проведи код-ревью вложенного файла."
    envelope = {
        "result": {
            "execution_plan": [
                {
                    "agent_key": "code-review",
                    "title": "Code Review",
                    "instruction": "Проведи детальный код-ревью файла.",
                }
            ]
        }
    }

    with patch.object(executor, "_resolve_configured_agent_name", return_value="Code Review"):
        step_defs = executor._extract_execution_step_definitions(
            run=run,
            envelope=envelope,
            fallback_agent="Code Review",
        )

    assert len(step_defs) == 1
    input_data = step_defs[0]["input_data"]
    assert input_data["source_task"] == run.user_task
    assert input_data["project_context"]["working_directory"] == "/tmp/project"
    assert input_data["input_files"][0]["relative_path"] == "benchmark-review-test.tsx"
    assert input_data["input_files"][0]["content"] == "const API_KEY = 'secret';"


def test_extract_governance_open_questions_excludes_system_diagnostics() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    questions = executor._extract_governance_open_questions(
        {
            "result": {
                "open_questions": [
                    "Какой список эндпоинтов считается критическим?",
                ],
                "missing_information": [
                    "Отсутствует требуемый исполнитель 'Senior Backend Architect' в списке доступных для исполнения.",
                    "Необходим доступ к ресурсу с компетенцией Backend Development.",  # noqa: RUF001
                ],
            }
        }
    )

    assert questions == ["Какой список эндпоинтов считается критическим?"]


@pytest.mark.asyncio
async def test_execute_run_fails_when_governance_agent_returns_plain_text(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    step = _make_step(agent_name="Business Architect", instruction="Analyze task")
    agents = {"Business Architect": _make_agent(name="Business Architect")}
    llm_service.complete = AsyncMock(return_value=_make_llm_response("analysis in prose"))

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.FAILED
    assert step.status == StepStatus.FAILED
    assert "strict JSON envelope" in (step.error or "")


def test_extract_manual_blocking_reason_from_qa_comment() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    reason = executor._extract_manual_blocking_reason(
        {
            "tests_passed": False,
            "comment": "Невозможно создать pull request: отсутствует доступ к репозиторию, требуется ручное действие.",
        }
    )

    assert reason is not None
    assert "pull request" in reason.lower()


def test_extract_manual_blocking_reason_from_explicit_flag() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    reason = executor._extract_manual_blocking_reason(
        {
            "requires_manual_action": True,
            "comment": "Need human approval for publish",
        }
    )

    assert reason == "Need human approval for publish"


def test_event_to_log_message_includes_failed_error_details() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    message = executor._event_to_log_message(
        EventType.RUN_STATUS_CHANGED,
        {"status": "failed", "error": "GitHub API error: bad credentials"},
    )

    assert "failed" in message
    assert "GitHub API error" in message


def test_is_pull_request_step_detects_markers() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    assert executor._is_pull_request_step("Create Pull Request with README changes") is True
    assert executor._is_pull_request_step("создай pull request в репозиторий") is True
    assert executor._is_pull_request_step("Проверь тесты и верни JSON") is False


def test_is_pull_request_step_ignores_context_only_suffix() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    instruction = (
        "Реализуй задачу и передай результат на тестирование.\n\n"
        "Context only (do not treat this as mandatory acceptance criteria for this step unless explicitly requested above):\n"
        "необходимо создать readme.md и создать pull request"
    )

    assert executor._is_pull_request_step(instruction) is False


def test_extract_github_repo_ref_parses_https_url() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    repo_ref = executor._extract_github_repo_ref(
        "необходимо создать readme для https://github.com/mogilevtsevdmitry/desert-cat-runner-v3"
    )

    assert repo_ref == ("mogilevtsevdmitry", "desert-cat-runner-v3")


def test_has_repo_scope_treats_empty_as_unknown_but_allowed() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    assert executor._has_repo_scope("") is True
    assert executor._has_repo_scope("read:user") is False
    assert executor._has_repo_scope("repo, read:user") is True


def test_render_step_output_for_context_prefers_structured_payload() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    rendered = executor._render_step_output_for_context(
        output_data={"tests_passed": False, "action_results": [{"type": "github.repo.read"}]},
        fallback_content="plain text",
    )

    assert '"tests_passed": false' in rendered
    assert "action_results" in rendered


def test_render_step_output_for_context_falls_back_to_content() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    rendered = executor._render_step_output_for_context(
        output_data={},
        fallback_content="plain text",
    )

    assert rendered == "plain text"


def test_get_project_base_dir_prefers_run_project_context(tmp_path) -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    workspace_root = tmp_path / "workspace"
    project_dir = workspace_root / "projects" / "demo"
    project_dir.mkdir(parents=True, exist_ok=True)

    run = _make_run(config={"project_context": {"working_directory": "projects/demo"}})

    resolved = executor._get_project_base_dir(run=run, workspace_root=workspace_root)

    assert resolved == project_dir.resolve()


@pytest.mark.asyncio
async def test_action_github_repo_read_falls_back_to_local_project_for_local_source(tmp_path) -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    workspace_root = tmp_path / "workspace"
    project_dir = workspace_root / "projects" / "demo"
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "README.md").write_text("# Demo\n\nLocal project", encoding="utf-8")
    (project_dir / "src").mkdir()
    (project_dir / "package.json").write_text('{"name":"demo"}', encoding="utf-8")

    run = _make_run(
        config={
            "workspace_id": "ws-1",
            "project_context": {
                "source_type": "local_path",
                "working_directory": "projects/demo",
            },
        }
    )

    with patch.object(executor, "_get_workspace_root_for_run", AsyncMock(return_value=workspace_root)):
        result = await executor._action_github_repo_read(
            run=run,
            action={"type": "github.repo.read", "repository": "current/project"},
        )

    assert result["success"] is True
    assert result["source_type"] == "local_path"
    assert result["working_directory"] == "projects/demo"
    assert result["readme_exists"] is True
    assert {entry["name"] for entry in result["root_entries"]} >= {"README.md", "package.json", "src"}


@pytest.mark.asyncio
async def test_action_system_file_read_returns_directory_listing(tmp_path: Path) -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    workspace_root = tmp_path / "workspace"
    project_dir = workspace_root / "projects" / "demo"
    (project_dir / "src").mkdir(parents=True, exist_ok=True)
    (project_dir / "src" / "index.js").write_text("console.log('ok')\n", encoding="utf-8")

    run = _make_run(
        config={
            "workspace_id": "ws-1",
            "project_context": {
                "source_type": "local_path",
                "working_directory": "projects/demo",
            },
        }
    )

    with patch.object(executor, "_get_workspace_root_for_run", AsyncMock(return_value=workspace_root)):
        result = await executor._action_system_file_read(run=run, action={"path": "src"})

    assert result["success"] is True
    assert result["kind"] == "directory"
    assert result["path"] == "projects/demo/src"
    assert result["entries"] == [{"name": "index.js", "type": "file"}]


@pytest.mark.asyncio
async def test_action_system_file_read_returns_soft_missing_result(tmp_path: Path) -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    workspace_root = tmp_path / "workspace"
    project_dir = workspace_root / "projects" / "demo"
    project_dir.mkdir(parents=True, exist_ok=True)

    run = _make_run(
        config={
            "workspace_id": "ws-1",
            "project_context": {
                "source_type": "local_path",
                "working_directory": "projects/demo",
            },
        }
    )

    with patch.object(executor, "_get_workspace_root_for_run", AsyncMock(return_value=workspace_root)):
        result = await executor._action_system_file_read(run=run, action={"path": "src/index.js"})

    assert result["success"] is False
    assert result["kind"] == "missing"
    assert result["not_found"] is True
    assert result["path"] == "projects/demo/src/index.js"


@pytest.mark.asyncio
async def test_resolve_workspace_path_normalizes_project_root_prefixed_relative_path(tmp_path: Path) -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    workspace_root = tmp_path / "Work" / "domrf" / "cms"
    project_dir = workspace_root / "strapi"
    project_dir.mkdir(parents=True, exist_ok=True)

    run = _make_run(
        config={
            "workspace_id": "ws-1",
            "project_context": {
                "source_type": "local_path",
                "working_directory": "strapi",
            },
        }
    )

    with patch.object(executor, "_get_workspace_root_for_run", AsyncMock(return_value=workspace_root)):
        resolved = await executor._resolve_workspace_path(
            run=run,
            raw_path="Work/domrf/cms/strapi",
            must_exist=True,
        )

    assert resolved == project_dir.resolve()


@pytest.mark.asyncio
async def test_resolve_workspace_path_normalizes_project_prefixed_child_path(tmp_path: Path) -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    workspace_root = tmp_path / "Work" / "domrf" / "cms"
    project_dir = workspace_root / "strapi"
    target_dir = project_dir / "src" / "extensions"
    target_dir.mkdir(parents=True, exist_ok=True)

    run = _make_run(
        config={
            "workspace_id": "ws-1",
            "project_context": {
                "source_type": "local_path",
                "working_directory": "strapi",
            },
        }
    )

    with patch.object(executor, "_get_workspace_root_for_run", AsyncMock(return_value=workspace_root)):
        resolved = await executor._resolve_workspace_path(
            run=run,
            raw_path="Work/domrf/cms/strapi/src/extensions",
            must_exist=True,
        )

    assert resolved == target_dir.resolve()


def test_extract_declared_actions_from_json_payload() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    step_output = {
        "summary": "done",
        "actions": [
            {"type": "system.file.read", "path": "README.md"},
            {"type": "github.repo.read", "repository": "owner/repo"},
        ],
    }

    actions = executor._extract_declared_actions(step_output, llm_content="")

    assert len(actions) == 2
    assert actions[0]["type"] == "system.file.read"
    assert actions[1]["type"] == "github.repo.read"


def test_extract_declared_actions_from_legacy_tool_call_payload() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    actions = executor._extract_declared_actions(
        {},
        llm_content=(
            "<tool_call>\n"
            "<function=system.file.read>\n"
            "<parameter=path>\n"
            "desert-cat-runner-v3\n"
            "</parameter>\n"
            "</function>\n"
            "</tool_call>"
        ),
    )

    assert actions == [{"type": "system.file.read", "path": "desert-cat-runner-v3"}]


def test_extract_declared_actions_from_last_json_block_with_actions() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    actions = executor._extract_declared_actions(
        {},
        llm_content=(
            "# Review\n\n"
            "```json\n"
            "[{\"path\":\"README.md\",\"line\":21}]\n"
            "```\n\n"
            "```json\n"
            "{\n"
            '  "summary": "Review complete",\n'
            '  "actions": [\n'
            '    {"type":"github.pr.comment","repository":"owner/repo","pr_number":3,"body":"Please fix README"}\n'
            "  ]\n"
            "}\n"
            "```"
        ),
    )

    assert actions == [
        {
            "type": "github.pr.comment",
            "repository": "owner/repo",
            "pr_number": 3,
            "body": "Please fix README",
        }
    ]


def test_build_internal_turn_guidance_blocks_repeated_repo_read() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    step = _make_step(instruction="создать pull request")

    guidance = executor._build_internal_turn_guidance(
        run=run,
        step_model=step,
        turn_index=1,
        last_step_output={"action_results": [{"type": "github.repo.read"}]},
        last_action_results=[
            {
                "type": "github.repo.read",
                "repository": "mogilevtsevdmitry/desert-cat-runner-v3",
            }
        ],
    )

    assert "Do not call `github.repo.read` again" in guidance
    assert "readme_md" in guidance


def test_action_result_map_reuses_prior_action_results() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    result_map = executor._action_result_map(
        {},
        [
            '{"action_results":[{"type":"github.repo.read","repository":"owner/repo","success":true,"default_branch":"main"}]}'
        ],
    )

    key = executor._action_signature(
        "github.repo.read",
        {"type": "github.repo.read", "repository": "owner/repo"},
    )
    assert result_map[key]["default_branch"] == "main"


def test_rewrite_declared_action_converts_repo_read_to_pr_read_for_pr_task() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    run.user_task = "проведи ревью PR https://github.com/mogilevtsevdmitry/desert-cat-runner-v3/pull/3"
    step = _make_step(instruction=run.user_task)

    rewritten = executor._rewrite_declared_action_for_runtime(
        run=run,
        step_model=step,
        action={"type": "github.repo.read", "repository": "mogilevtsevdmitry/desert-cat-runner-v3"},
        llm_content="",
        prior_outputs=[],
    )

    assert rewritten["type"] == "github.pr.read"
    assert rewritten["pr_number"] == 3


def test_has_substantive_step_result_is_false_for_action_only_json() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    action_only_json = '{"summary":"Collecting PR data first","actions":[{"type":"github.repo.read","repository":"owner/repo"}]}'

    result = executor._has_substantive_step_result(
        step_output={
            "summary": "Collecting PR data first",
            "actions": [{"type": "github.repo.read", "repository": "owner/repo"}],
            "action_results": [{"type": "github.repo.read", "repository": "owner/repo", "success": True}],
            "content": action_only_json,
        },
        llm_content=action_only_json,
        run_task="проведи ревью PR https://github.com/owner/repo/pull/3",
    )

    assert result is False


def test_has_substantive_step_result_is_false_for_prose_with_declared_read_only_action() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    llm_content = (
        "Для выполнения задачи мне необходимо ознакомиться со структурой проекта.\n"  # noqa: RUF001
        '{"actions":[{"type":"github.repo.read","repository":"current/project"}]}'
    )

    result = executor._has_substantive_step_result(
        step_output={
            "summary": "Сначала изучу проект",
            "action_results": [{"type": "github.repo.read", "repository": "current/project", "success": True}],
            "content": llm_content,
        },
        llm_content=llm_content,
        run_task="Необходимо реализовать интеграцию SIEM",
    )

    assert result is False


def test_should_continue_implementation_step_after_read_only_project_inspection() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    run.user_task = "Необходимо реализовать интеграцию SIEM в Strapi"
    step = _make_step(
        agent_name="Senior Backend Architect",
        instruction="Реализовать интеграцию и сначала прочитать структуру проекта",
        order=3,
    )
    step.title = "Реализация"
    step.input_data = {"phase": "execution", "execution_plan_step": True}

    should_continue = executor._should_continue_agent_step_turn(
        run=run,
        step_model=step,
        step_output={
            "summary": "Подготовлен план реализации",
            "action_results": [{"type": "github.repo.read", "source_type": "local_path"}],
        },
        llm_content='{"summary":"Подготовлен план реализации","actions":[{"type":"github.repo.read","repository":"current_project"}]}',
        action_results=[{"type": "github.repo.read", "source_type": "local_path"}],
    )

    assert should_continue is True


def test_should_not_continue_implementation_step_after_file_write() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    run.user_task = "Необходимо реализовать интеграцию SIEM в Strapi"
    step = _make_step(
        agent_name="Senior Backend Architect",
        instruction="Реализовать интеграцию",
        order=3,
    )
    step.title = "Реализация"
    step.input_data = {"phase": "execution", "execution_plan_step": True}

    should_continue = executor._should_continue_agent_step_turn(
        run=run,
        step_model=step,
        step_output={
            "summary": "Код записан",
            "action_results": [{"type": "system.file.write", "path": "src/extensions/siem-logger/index.js"}],
        },
        llm_content='{"summary":"Код записан","actions":[{"type":"system.file.write","path":"src/extensions/siem-logger/index.js","content":"..."}]}',
        action_results=[{"type": "system.file.write", "path": "src/extensions/siem-logger/index.js"}],
    )

    assert should_continue is False


def test_has_substantive_step_result_is_false_for_review_context_probe_after_file_read() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    llm_content = json.dumps(
        {
            "version": "agent_result_v1",
            "agent_role": "code-review",
            "status": "success",
            "summary": "Начат процесс аудита файла benchmark-review-test.tsx. Выполняется чтение файла для проведения детального анализа.",
            "result": {
                "verdict": "need_more_context",
                "scope": "Анализ файла benchmark-review-test.tsx",
                "findings": [],
                "inline_comments": [],
                "strengths": [],
                "non_blocking_suggestions": [],
                "context_gaps": [
                    "Файл benchmark-review-test.tsx не был прочитан. Необходимо получить содержимое файла для проведения построчного анализа."
                ],
                "required_fixes": [],
                "artifacts": [],
            },
            "decision": {
                "type": "complete_step",
                "target": {
                    "agent_key": "code-review",
                    "agent": "Code Review",
                    "instruction": "Прочитать файл benchmark-review-test.tsx и приступить к анализу.",
                    "reason": "Для выполнения аудита необходимо сначала получить доступ к коду.",
                },
            },
            "actions": [
                {
                    "type": "system.file.read",
                    "path": "benchmark-review-test.tsx",
                }
            ],
        },
        ensure_ascii=False,
    )

    result = executor._has_substantive_step_result(
        step_output={
            "version": "agent_result_v1",
            "agent_role": "code-review",
            "status": "success",
            "summary": "Начат процесс аудита файла benchmark-review-test.tsx. Выполняется чтение файла для проведения детального анализа.",
            "result": {
                "verdict": "need_more_context",
                "scope": "Анализ файла benchmark-review-test.tsx",
                "findings": [],
                "inline_comments": [],
                "strengths": [],
                "non_blocking_suggestions": [],
                "context_gaps": [
                    "Файл benchmark-review-test.tsx не был прочитан. Необходимо получить содержимое файла для проведения построчного анализа."
                ],
                "required_fixes": [],
                "artifacts": [],
            },
            "decision": {
                "type": "complete_step",
                "target": {
                    "agent_key": "code-review",
                    "agent": "Code Review",
                    "instruction": "Прочитать файл benchmark-review-test.tsx и приступить к анализу.",
                    "reason": "Для выполнения аудита необходимо сначала получить доступ к коду.",
                },
            },
            "actions": [{"type": "system.file.read", "path": "benchmark-review-test.tsx"}],
            "action_results": [{"type": "system.file.read", "path": "benchmark-review-test.tsx", "success": True}],
            "content": llm_content,
        },
        llm_content=llm_content,
        run_task="необходимо провести код ревью вложенного файла и составить отчет в формате markdown",
    )

    assert result is False


def test_should_continue_review_step_after_file_read_context_probe() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    run.user_task = "необходимо провести код ревью вложенного файла и составить отчет в формате markdown"
    step = _make_step(
        agent_name="Code Review",
        instruction="Проведи код-ревью вложенного файла и составь отчет в формате markdown",
        order=1,
    )
    step.title = "Code Review"
    step.input_data = {"phase": "execution", "execution_plan_step": True}
    llm_content = json.dumps(
        {
            "version": "agent_result_v1",
            "agent_role": "code-review",
            "status": "success",
            "summary": "Начат процесс аудита файла benchmark-review-test.tsx. Выполняется чтение файла для проведения детального анализа.",
            "result": {
                "verdict": "need_more_context",
                "findings": [],
                "inline_comments": [],
                "strengths": [],
                "context_gaps": ["Файл ещё не был прочитан."],
                "required_fixes": [],
            },
            "decision": {
                "type": "complete_step",
                "target": {
                    "instruction": "Прочитать файл benchmark-review-test.tsx и приступить к анализу.",
                },
            },
            "actions": [{"type": "system.file.read", "path": "benchmark-review-test.tsx"}],
        },
        ensure_ascii=False,
    )

    should_continue = executor._should_continue_agent_step_turn(
        run=run,
        step_model=step,
        step_output={
            **json.loads(llm_content),
            "action_results": [{"type": "system.file.read", "path": "benchmark-review-test.tsx", "success": True}],
        },
        llm_content=llm_content,
        action_results=[{"type": "system.file.read", "path": "benchmark-review-test.tsx", "success": True}],
    )

    assert should_continue is True


def test_architecture_execution_step_does_not_require_implementation_side_effect() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    run.user_task = "Интегрировать SIEM логирование в Strapi"
    step = _make_step(
        agent_name="Senior Backend Architect",
        instruction="Спроектировать механизм перехвата событий и подготовить финальный архитектурный пакет",
        order=2,
    )
    step.title = "Архитектурный дизайн"
    step.input_data = {"phase": "execution", "execution_plan_step": True}

    requires_side_effect = executor._step_requires_implementation_output(
        run=run,
        step_model=step,
    )

    assert requires_side_effect is False


def test_diagnose_non_final_execution_step_reports_handoff_instead_of_changes() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    run.user_task = "Необходимо реализовать интеграцию SIEM в Strapi"
    step = _make_step(
        agent_name="Senior Backend Architect",
        instruction="Реализовать модуль логирования",
        order=4,
    )
    step.title = "Реализация логирования"
    step.input_data = {"phase": "execution", "execution_plan_step": True}

    diagnostic = executor._diagnose_non_final_execution_step(
        run=run,
        step_model=step,
        last_step_output={
            "result": {"architecture": {}, "implementation_blueprint": {}},
            "decision": {
                "type": "complete_step",
                "target": {
                    "agent": "Backend Developer",
                    "instruction": "Начать реализацию",
                },
            },
            "action_results": [{"type": "github.repo.read", "repository": "current_project"}],
        },
    )

    assert diagnostic is not None
    assert "read-only mode" in diagnostic or "another plan/handoff" in diagnostic


@pytest.mark.asyncio
async def test_apply_execution_step_outcome_appends_next_step_from_handoff() -> None:
    session = AsyncMock()
    executor = SequentialExecutor(session, AsyncMock())
    run = _make_run(
        config={
            "available_execution_agents": [
                {"key": "qa", "name": "QA"},
            ]
        }
    )
    step = _make_step(agent_name="Senior Backend Architect", instruction="Реализовать модуль", order=4, status=StepStatus.COMPLETED)
    step.input_data = {"phase": "execution", "execution_plan_step": True}
    step.output_data = {
        "version": "agent_result_v1",
        "decision": {
            "type": "handoff",
            "target": {
                "agent_key": "qa",
                "instruction": "Проверь реализацию",
                "title": "QA Gate",
            },
        },
        "actions": [],
    }
    emitter = MagicMock()
    emitter.emit = MagicMock()

    with (
        patch.object(executor, "_has_future_steps", AsyncMock(return_value=False)),
        patch.object(executor, "_append_linear_step", AsyncMock()) as append_step,
    ):
        outcome = await executor._apply_execution_step_outcome(
            run=run,
            step_model=step,
            agents={"QA": _make_agent(name="QA")},
            emitter=emitter,
        )

    assert outcome is None
    append_step.assert_awaited_once()
    appended = append_step.await_args.kwargs["step_def"]
    assert appended["agent_name"] == "QA"
    assert appended["instruction"] == "Проверь реализацию"


@pytest.mark.asyncio
async def test_apply_execution_step_outcome_maps_generic_developer_to_current_executor() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(config={"available_execution_agents": []})
    step = _make_step(agent_name="Senior Backend Architect", instruction="Реализовать модуль", order=4, status=StepStatus.COMPLETED)
    step.input_data = {"phase": "execution", "execution_plan_step": True}
    step.output_data = {
        "version": "agent_result_v1",
        "decision": {
            "type": "complete_step",
            "target": {
                "agent": "developer",
                "instruction": "Продолжай реализацию middleware",
            },
        },
        "actions": [],
    }

    with (
        patch.object(executor, "_has_future_steps", AsyncMock(return_value=False)),
        patch.object(executor, "_append_linear_step", AsyncMock()) as append_step,
    ):
        await executor._apply_execution_step_outcome(
            run=run,
            step_model=step,
            agents={"Senior Backend Architect": _make_agent(name="Senior Backend Architect")},
            emitter=MagicMock(emit=MagicMock()),
        )

    appended = append_step.await_args.kwargs["step_def"]
    assert appended["agent_name"] == "Senior Backend Architect"


@pytest.mark.asyncio
async def test_apply_execution_step_outcome_skips_when_future_steps_already_exist() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(config={"available_execution_agents": [{"key": "qa", "name": "QA"}]})
    step = _make_step(agent_name="Senior Backend Architect", instruction="Реализовать модуль", order=4, status=StepStatus.COMPLETED)
    step.input_data = {"phase": "execution", "execution_plan_step": True}
    step.output_data = {
        "version": "agent_result_v1",
        "decision": {
            "type": "handoff",
            "target": {
                "agent_key": "qa",
                "instruction": "Проверь реализацию",
            },
        },
        "actions": [],
    }

    with (
        patch.object(executor, "_has_future_steps", AsyncMock(return_value=True)),
        patch.object(executor, "_append_linear_step", AsyncMock()) as append_step,
    ):
        outcome = await executor._apply_execution_step_outcome(
            run=run,
            step_model=step,
            agents={"QA": _make_agent(name="QA")},
            emitter=MagicMock(emit=MagicMock()),
        )

    assert outcome is None
    append_step.assert_not_awaited()


def test_derive_validation_outcome_maps_qa_fail_verdict() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())

    outcome = executor._derive_validation_outcome(
        {
            "status": "success",
            "summary": "QA-проверка реализации логирования SIEM: выявлена неполная реализация.",
            "result": {
                "verdict": "fail",
                "blocking_issues": ["Реализация не завершена"],
            },
        }
    )

    assert outcome == "fail"


@pytest.mark.asyncio
async def test_apply_validation_step_outcome_requeues_previous_implementation_agent_on_fail() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(config={"available_execution_agents": [{"key": "senior-backend-developer", "name": "Senior Backend Developer"}]})
    step = _make_step(agent_name="QA", instruction="Проверь реализацию", order=4, status=StepStatus.COMPLETED, title="Верификация")
    step.input_data = {"phase": "execution", "execution_plan_step": True}
    step.output_data = {
        "version": "agent_result_v1",
        "status": "success",
        "summary": "QA-проверка реализации логирования SIEM: выявлена неполная реализация.",
        "result": {
            "verdict": "fail",
            "required_fixes": ["Доработать middleware и hooks"],
            "blocking_issues": ["Реализация неполная"],
        },
        "decision": {
            "type": "handoff",
            "target": {
                "agent_key": "senior-backend-developer",
                "agent": "Senior Backend Developer",
                "instruction": "Исправь неполную реализацию middleware и hooks.",
            },
        },
    }

    with patch.object(executor, "_replace_future_linear_steps", AsyncMock()) as replace_steps:
        outcome = await executor._apply_validation_step_outcome(
            run=run,
            step_model=step,
            agents={"Senior Backend Developer": _make_agent(name="Senior Backend Developer"), "QA": _make_agent(name="QA")},
            emitter=MagicMock(emit=MagicMock()),
        )

    assert outcome is None
    replace_steps.assert_awaited_once()
    step_defs = replace_steps.await_args.kwargs["step_defs"]
    assert step_defs[0]["agent_name"] == "Senior Backend Developer"
    assert "Исправь" in step_defs[0]["instruction"]
    assert step_defs[1]["agent_name"] == "QA"


@pytest.mark.asyncio
async def test_apply_validation_step_outcome_pauses_on_blocked() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(status=RunStatus.RUNNING)
    step = _make_step(agent_name="QA", instruction="Проверь реализацию", order=4, status=StepStatus.COMPLETED, title="Верификация")
    step.input_data = {"phase": "execution", "execution_plan_step": True}
    step.output_data = {
        "version": "agent_result_v1",
        "status": "blocked",
        "summary": "Недостаточно данных для QA-решения.",
        "result": {
            "verdict": "blocked",
            "open_questions": ["Нужны изменённые файлы реализации"],
        },
        "decision": {
            "type": "blocked",
            "target": {
                "reason": "Нужны изменённые файлы реализации",
            },
        },
    }
    emitter = MagicMock()
    emitter.emit = MagicMock()

    outcome = await executor._apply_validation_step_outcome(
        run=run,
        step_model=step,
        agents={"QA": _make_agent(name="QA")},
        emitter=emitter,
    )

    assert outcome == "paused"
    assert run.status == RunStatus.NEEDS_CLARIFICATION
    assert "Нужны изменённые файлы" in run.blocked_reason


def test_ensure_action_permission_supports_alias_grants() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    agent = _make_agent(tool_grants=["system.read"])

    executor._ensure_action_permission(agent, "system.file.read")


def test_ensure_action_permission_allows_platform_artifact_create_without_grant() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    agent = _make_agent(tool_grants=[])

    executor._ensure_action_permission(agent, "platform.artifact.create")


def test_ensure_action_permission_raises_when_missing_grant() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    agent = _make_agent(tool_grants=["system.read"])

    with pytest.raises(ExecutionError):
        executor._ensure_action_permission(agent, "github.repo.read")


@pytest.mark.asyncio
async def test_enforce_action_runtime_permissions_blocks_disallowed_network_domain() -> None:
    from libs.permissions.enforcement import PolicyResult

    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(
        config={
            "workspace_id": "ws-1",
            "permission_profile_id": "perm-runtime",
            "queue_policy": {
                "bucket": "work-item:root-1",
                "concurrency_limit": 1,
                "auto_resume_on_approval": True,
            },
        }
    )
    step = _make_step()
    agent = _make_agent(permission_profile_id="perm-1")

    class FakeEnforcer:
        def check_network(self, domain: str) -> PolicyResult:
            return PolicyResult(allowed=False, reason=f"Domain '{domain}' not in allowed list")

    with patch.object(executor._policy_gate, "get_permission_enforcer", AsyncMock(return_value=FakeEnforcer())):
        with pytest.raises(ExecutionError, match="not in allowed list"):
            await executor._enforce_action_runtime_permissions(
                run=run,
                step_model=step,
                agent=agent,
                action={"url": "https://evil.example/api"},
                action_type="system.network.fetch",
            )


@pytest.mark.asyncio
async def test_enforce_action_runtime_permissions_allows_preapproved_file_write() -> None:
    from pathlib import Path

    from libs.domain.enums import ApprovalStatus
    from libs.permissions.enforcement import PolicyResult

    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(
        config={
            "workspace_id": "ws-1",
            "permission_profile_id": "perm-runtime",
            "queue_policy": {
                "bucket": "work-item:root-1",
                "concurrency_limit": 1,
                "auto_resume_on_approval": True,
            },
        }
    )
    step = _make_step()
    agent = _make_agent(permission_profile_id="perm-1")

    class FakeEnforcer:
        def check_file_write(self, path: str) -> PolicyResult:
            return PolicyResult(allowed=True, requires_approval=True)

    approval = MagicMock()
    approval.id = "approval-1"
    approval.status = ApprovalStatus.APPROVED
    approval.request_payload = {
        "approval_key": executor._build_action_approval_key(
            action_type="system.file.write",
            action={"path": "src/app.py", "content": "print('ok')"},
        )
    }

    with (
        patch.object(executor._policy_gate, "get_permission_enforcer", AsyncMock(return_value=FakeEnforcer())),
        patch.object(executor, "_resolve_workspace_path", AsyncMock(return_value=Path("/tmp/workspace/src/app.py"))),
        patch.object(executor._policy_gate, "get_latest_matching_action_approval", AsyncMock(return_value=approval)),
        patch("libs.engine.policy_gate.ApprovalService.create_approval", new=AsyncMock()) as create_approval,
    ):
        await executor._enforce_action_runtime_permissions(
            run=run,
            step_model=step,
            agent=agent,
            action={"path": "src/app.py", "content": "print('ok')"},
            action_type="system.file.write",
        )

    create_approval.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_run_pauses_when_file_write_requires_approval(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    from pathlib import Path

    from libs.permissions.enforcement import PolicyResult

    run = _make_run(
        config={
            "workspace_id": "ws-1",
            "permission_profile_id": "perm-runtime",
            "queue_policy": {
                "bucket": "work-item:root-1",
                "concurrency_limit": 1,
                "auto_resume_on_approval": True,
            },
        }
    )
    run.user_task = "Обнови файл конфигурации"
    step = _make_step(instruction="Обнови файл конфигурации")
    agents = {
        "developer": _make_agent(
            tool_grants=["system.file_write"],
            permission_profile_id="perm-1",
        )
    }
    llm_service.complete = AsyncMock(
        return_value=_make_llm_response(
            '{"summary":"config updated","actions":[{"type":"system.file.write","path":"config/app.yml","content":"value: 1"}]}'
        )
    )

    executor = SequentialExecutor(session, llm_service, context_builder)

    class FakeEnforcer:
        def check_file_write(self, path: str) -> PolicyResult:
            return PolicyResult(allowed=True, requires_approval=True)

    approval = MagicMock()
    approval.id = "approval-1"

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(executor._policy_gate, "get_permission_enforcer", AsyncMock(return_value=FakeEnforcer())),
        patch.object(executor, "_resolve_workspace_path", AsyncMock(return_value=Path("/tmp/workspace/config/app.yml"))),
        patch.object(executor._policy_gate, "get_latest_matching_action_approval", AsyncMock(return_value=None)),
        patch("libs.engine.policy_gate.ApprovalService.create_approval", new=AsyncMock(return_value=approval)) as create_approval,
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.PAUSED
    assert step.status == StepStatus.PAUSED
    assert run.blocked_reason == "Action 'system.file.write' requires approval"
    create_approval.assert_awaited_once()
    approval_payload = create_approval.await_args.kwargs["request_payload"]
    assert approval_payload["permission_profile_id"] == "perm-runtime"
    assert approval_payload["queue_policy"]["bucket"] == "work-item:root-1"


def test_default_requested_artifact_filename_uses_step_title() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    step = _make_step(title="Code Review Report")

    assert executor._default_requested_artifact_filename(step_model=step) == "code-review-report.md"


def test_step_requests_downloadable_artifact_detects_markdown_report_request() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    run.user_task = "Проведи код-ревью и создай отчет в формате Markdown"
    step = _make_step(instruction=run.user_task)

    assert executor._step_requests_downloadable_artifact(run=run, step_model=step) is True


def test_step_requests_downloadable_artifact_ignores_governance_steps() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run()
    run.user_task = "Проведи код-ревью и создай отчет в формате Markdown"
    governance_step = _make_step(agent_name="Business Architect", instruction=run.user_task, title="Business Analysis")
    review_step = _make_step(agent_name="Code Review", instruction=run.user_task, title="Code Review")

    assert executor._step_requests_downloadable_artifact(run=run, step_model=governance_step) is False
    assert executor._step_requests_downloadable_artifact(run=run, step_model=review_step) is True


def test_create_generated_artifact_adds_artifact_model(session: AsyncMock) -> None:
    executor = SequentialExecutor(session, AsyncMock())
    run = _make_run(run_id="run-1")
    step = _make_step(step_id="step-1", run_id="run-1", title="Review Report")

    with patch.object(
        executor,
        "_persist_named_artifact_file",
        return_value=("runs/run-1/steps/step-1/review-report.md", True),
    ):
        result = executor._create_generated_artifact(
            run=run,
            step_model=step,
            filename="review-report.md",
            content="# Review\n",
            mime_type="text/markdown",
            metadata={"kind": "generated_report"},
            tags=["generated", "report"],
        )

    assert result["path"].endswith("review-report.md")
    assert session.add.call_count >= 1


def test_build_requested_artifact_markdown_renders_detailed_review_report() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(
        run_id="run-1",
        config={"input_files": [{"name": "benchmark-review-test.tsx", "relative_path": "benchmark-review-test.tsx"}]},
    )
    run.user_task = "Проведи код-ревью и составь отчет в формате Markdown"
    step = _make_step(agent_name="Code Review", instruction=run.user_task, title="Code Review")
    payload = {
        "version": "agent_result_v1",
        "agent_role": "elite_code_review_agent",
        "summary": "Найдены критические проблемы безопасности и корректности.",
        "result": {
            "verdict": "request_changes",
            "scope": "benchmark-review-test.tsx",
            "pr_summary": "Компонент реализует dashboard для работы с задачами, но содержит критические security и correctness дефекты.",
            "stack": "React + TypeScript",
            "metrics": {"blockers": 1, "majors": 1, "files_reviewed": 1},
            "findings": [
                {
                    "id": "CR-001",
                    "severity": "blocker",
                    "mandatory": "must_fix",
                    "critical": True,
                    "important": True,
                    "category": "security",
                    "where": "benchmark-review-test.tsx:57",
                    "problem": "Hardcoded API key в клиентском коде.",
                    "why_it_matters": "Секрет попадет в браузер и может быть скомпрометирован.",
                    "proposal": "Перенести секрет на backend и ротировать ключ.",
                    "code_quote": 'const API_KEY = "secret";',
                    "example_fix": "const apiBaseUrl = import.meta.env.VITE_API_BASE_URL;",
                    "merge_blocker_reason": "Любой пользователь сможет извлечь секрет из клиентского бандла.",
                    "confidence": 0.98,
                    "blocks_merge": True,
                },
                {
                    "id": "CR-014",
                    "severity": "minor",
                    "category": "maintainability",
                    "where": "benchmark-review-test.tsx:301",
                    "problem": "Часть UI-логики смешана с сетевыми вызовами.",
                    "why_it_matters": "Это усложняет тестирование и сопровождение.",
                    "proposal": "Вынести сетевую логику в отдельный hook.",
                }
            ],
            "inline_comments": [
                {
                    "path": "benchmark-review-test.tsx",
                    "line": 62,
                    "title": "Ошибка даты",
                    "comment": "Используйте getDate() вместо getDay().",
                    "suggestion": "Замените getDay() на getDate(), а month делайте +1.",
                }
            ],
            "strengths": ["Компоненты разделены по зонам ответственности."],
            "required_fixes": ["Убрать hardcoded API key."],
            "non_blocking_suggestions": [{"category": "maintainability", "suggestion": "Вынести API-логику в отдельный слой."}],
            "deferred_items": ["После исправления blocker можно отдельно улучшить архитектуру data layer."],
            "risks": ["Есть риск XSS при небезопасном рендеринге пользовательского ввода."],
            "context_gaps": ["Не предоставлен backend-контракт API."],
            "recommended_resolution": "Сначала убрать секреты и XSS-вектор, затем исправить reliability-проблемы и повторно запустить ревью.",
        },
    }

    report = executor._build_requested_artifact_markdown(
        run=run,
        step_model=step,
        step_output=payload,
        final_content=json.dumps(payload, ensure_ascii=False),
    )

    assert report is not None
    assert "# Code Review - `benchmark-review-test.tsx`" in report
    assert "## 1. Итоговый вердикт" in report
    assert "## 2. Краткое резюме PR" in report
    assert "## 3. Что хорошо" in report
    assert "#### CR-001" in report
    assert "### 🔴 BLOCKERS" in report
    assert "### 🟠 MAJOR" not in report
    assert "### 🟡 MINOR" in report
    assert "### 💡 SUGGESTIONS" in report
    assert "## 5. Inline-комментарии" in report
    assert "## 6. Что можно отложить (не блокирует merge)" in report
    assert "## 7. Риски и пробелы контекста" in report
    assert "## 8. Рекомендованное решение" in report
    assert "```ts" in report
    assert "**maintainability**: Вынести API-логику в отдельный слой." in report
    assert "{'category'" not in report


@pytest.mark.asyncio
async def test_action_platform_artifact_create_upgrades_review_markdown_from_payload(session: AsyncMock) -> None:
    executor = SequentialExecutor(session, AsyncMock())
    run = _make_run(run_id="run-1")
    run.user_task = "Проведи код-ревью и создай отчет в формате Markdown"
    step = _make_step(step_id="step-1", run_id="run-1", agent_name="Code Review", instruction=run.user_task, title="Code Review")
    payload = {
        "version": "agent_result_v1",
        "agent_role": "elite_code_review_agent",
        "summary": "Найдены критические замечания.",
        "result": {
            "verdict": "request_changes",
            "scope": "benchmark-review-test.tsx",
            "findings": [
                {
                    "id": "CR-001",
                    "severity": "blocker",
                    "mandatory": "must_fix",
                    "critical": True,
                    "important": True,
                    "category": "security",
                    "where": "benchmark-review-test.tsx:57",
                    "problem": "Hardcoded API key в клиентском коде.",
                    "why_it_matters": "Секрет будет доступен в браузере.",
                    "proposal": "Убрать ключ из frontend.",
                    "blocks_merge": True,
                }
            ],
            "required_fixes": ["Убрать hardcoded API key."],
        },
    }

    with patch.object(executor, "_create_generated_artifact", return_value={"success": True, "path": "runs/run-1/steps/step-1/review-report.md"}) as create_artifact:
        await executor._action_platform_artifact_create(
            run=run,
            step_model=step,
            action={"filename": "review-report.md", "content": "# short report", "mime_type": "text/markdown"},
            llm_content=json.dumps(payload, ensure_ascii=False),
        )

    assert create_artifact.call_count == 1
    artifact_content = create_artifact.call_args.kwargs["content"]
    assert "## 1. Итоговый вердикт" in artifact_content
    assert "#### CR-001" in artifact_content
    assert "## 8. Рекомендованное решение" in artifact_content


@pytest.mark.asyncio
async def test_apply_validation_step_outcome_allows_review_only_terminal_result() -> None:
    executor = SequentialExecutor(AsyncMock(), AsyncMock())
    run = _make_run(status=RunStatus.RUNNING, config={"task_intent": "review"})
    run.user_task = "Проведи только код-ревью вложенного файла и подготовь отчет."
    step = _make_step(agent_name="Code Review", title="Code Review", instruction=run.user_task, order=2)
    step.output_data = {
        "status": "success",
        "result": {
            "verdict": "request_changes",
            "findings": [{"id": "CR-001", "problem": "Hardcoded API key"}],
        },
        "decision": {
            "target": {
                "agent_key": "developer",
                "agent": "Frontend Developer",
            }
        },
    }
    emitter = MagicMock()

    with (
        patch.object(executor, "_replace_future_linear_steps", new=AsyncMock()) as replace_steps,
        patch.object(executor, "_find_previous_implementation_agent_name", new=AsyncMock(return_value="developer")) as find_agent,
    ):
        outcome = await executor._apply_validation_step_outcome(
            run=run,
            step_model=step,
            agents={"developer": _make_agent()},
            emitter=emitter,
        )

    assert outcome is None
    assert run.status == RunStatus.RUNNING
    assert replace_steps.await_count == 0
    assert find_agent.await_count == 0
    emitter.emit.assert_not_called()


@pytest.mark.asyncio
async def test_execute_run_pr_step_fails_without_github_connection(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    run.user_task = (
        "нужно создать README и pull request в "
        "https://github.com/mogilevtsevdmitry/desert-cat-runner-v3"
    )
    step = _make_step(instruction="Подготовь описание и создай Pull Request")
    agents = {
        "developer": _make_agent(
            tool_grants=["github.repo.read", "github.pr.create"],
        )
    }

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(executor, "_get_latest_github_connection", AsyncMock(return_value=None)),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.FAILED
    assert step.status == StepStatus.FAILED
    assert "No connected GitHub account found" in (step.error or "")


@pytest.mark.asyncio
async def test_execute_run_marks_step_failed_when_declared_action_errors(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    run.user_task = "simple task"
    step = _make_step(instruction="Выполни задачу")
    llm_service.complete = AsyncMock(
        return_value=_make_llm_response(
            '{"summary":"x","actions":[{"type":"github.repo.read","repository":"owner/repo"}]}'
        )
    )
    agents = {"developer": _make_agent(tool_grants=[])}

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.FAILED
    assert step.status == StepStatus.FAILED
    assert "has no permission" in (step.error or "")


@pytest.mark.asyncio
async def test_execute_run_pr_step_supports_legacy_tool_call_then_final_pr(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    run.user_task = (
        "необходимо создать readme.md по проекту "
        "https://github.com/mogilevtsevdmitry/desert-cat-runner-v3 и создать pull request"
    )
    step = _make_step(
        instruction="необходимо создать readme.md по проекту https://github.com/mogilevtsevdmitry/desert-cat-runner-v3 и создать pull request"
    )
    agents = {
        "developer": _make_agent(
            tool_grants=["github.repo.read", "github.pr.create"],
        )
    }
    llm_service.complete = AsyncMock(
        side_effect=[
            _make_llm_response(
                "<tool_call>\n"
                "<function=system.file.read>\n"
                "<parameter=path>\n"
                "desert-cat-runner-v3\n"
                "</parameter>\n"
                "</function>\n"
                "</tool_call>"
            ),
            _make_llm_response('{"summary":"done","readme_md":"# desert-cat-runner-v3\\n\\nREADME body"}'),
        ]
    )

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(
            executor,
            "_get_latest_github_connection",
            AsyncMock(return_value=MagicMock(scope="", access_token="token")),
        ),
        patch.object(
            executor,
            "_action_github_repo_read",
            AsyncMock(return_value={"success": True, "repository": "mogilevtsevdmitry/desert-cat-runner-v3"}),
        ) as repo_read,
        patch.object(
            executor,
            "_create_github_pr",
            AsyncMock(
                return_value={
                    "pr_created": True,
                    "pr_url": "https://github.com/mogilevtsevdmitry/desert-cat-runner-v3/pull/1",
                    "pr_number": 1,
                    "branch_name": "ao/run-step-0",
                    "repository": "mogilevtsevdmitry/desert-cat-runner-v3",
                }
            ),
        ) as create_pr,
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.COMPLETED
    assert step.status == StepStatus.COMPLETED
    assert step.output_data["pr_created"] is True
    assert llm_service.complete.await_count == 2
    repo_read.assert_awaited_once()
    create_pr.assert_awaited_once()


@pytest.mark.asyncio
async def test_execute_run_pr_review_step_reads_pr_then_returns_review(
    session: AsyncMock,
    llm_service: AsyncMock,
    context_builder: MagicMock,
) -> None:
    run = _make_run()
    run.user_task = "проведи ревью PR https://github.com/mogilevtsevdmitry/desert-cat-runner-v3/pull/3"
    step = _make_step(instruction=run.user_task)
    agents = {
        "developer": _make_agent(
            tool_grants=["github.repo.read"],
        )
    }
    llm_service.complete = AsyncMock(
        side_effect=[
            _make_llm_response(
                '{"summary":"Собираю данные по PR","actions":[{"type":"github.repo.read","repository":"mogilevtsevdmitry/desert-cat-runner-v3"}]}'
            ),
            _make_llm_response(
                "Найден один риск: README отсутствует, поэтому onboarding проекта затруднён. "
                "Рекомендация: принять PR только после добавления базовой документации."
            ),
        ]
    )

    executor = SequentialExecutor(session, llm_service, context_builder)

    with (
        patch.object(executor, "_get_run", return_value=run),
        patch.object(executor, "_get_steps", return_value=[step]),
        patch.object(
            executor,
            "_action_github_pr_read",
            AsyncMock(
                return_value={
                    "success": True,
                    "repository": "mogilevtsevdmitry/desert-cat-runner-v3",
                    "pr_number": 3,
                    "title": "docs: add README",
                    "changed_files": [{"filename": "README.md", "status": "added", "patch": "# title"}],
                }
            ),
        ) as pr_read,
    ):
        await executor.execute_run("run-1", agents)

    assert run.status == RunStatus.COMPLETED
    assert step.status == StepStatus.COMPLETED
    assert "Рекомендация" in (step.output_summary or "")
    assert llm_service.complete.await_count == 2
    pr_read.assert_awaited_once()
