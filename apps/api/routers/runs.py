"""Run management endpoints."""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from apps.api.dependencies import get_db, get_llm_service, get_run_dispatcher, get_tenant_context
from apps.api.schemas.requests import CreateRunRequest, ImproveTaskRequest
from apps.api.schemas.responses import (
    ArtifactContentResponse,
    ArtifactResponse,
    DecisionTraceResponse,
    EventResponse,
    ExecutionSummaryResponse,
    ImproveTaskResponse,
    LogEventResponse,
    RunDetailResponse,
    RunResponse,
    StepResponse,
    UsageResponse,
)
from apps.api.schemas.work_items import RunTreeNodeResponse, RunTreeResponse, RunTreeSummaryResponse
from libs.domain.config import get_settings
from libs.domain.db.models import (
    ArtifactModel,
    DecisionTraceModel,
    EventModel,
    GitHubConnectionModel,
    LedgerEventModel,
    LogEventModel,
    RunModel,
    StepModel,
    WorkspaceModel,
)
from libs.domain.enums import RunStatus, StepStatus
from libs.domain.task_intent import allows_validation_without_implementation, classify_task_intent
from libs.domain.tenancy import TenantContext
from libs.github.service import GitHubConnectionService
from libs.planner.service import PlannerService
from libs.planner.validator import PipelineValidationError
from libs.providers.service import ProviderService
from libs.registry.service import AgentRegistryService
from libs.runtime.llm_models import LLMMessage
from libs.runtime.llm_service import LLMService

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])

PRE_ANALYSIS_AGENT_SEQUENCE = ("Business Architect", "Tech Lead")


def _run_response(r: RunModel) -> RunResponse:
    config = r.config if isinstance(r.config, dict) else {}
    return RunResponse(
        id=r.id,
        user_task=r.user_task,
        display_title=str(config.get("display_title", "")).strip() or None,
        idempotency_key=getattr(r, "idempotency_key", None),
        status=r.status,
        config=r.config,
        workspace_id=getattr(r, "workspace_id", None),
        parent_run_id=getattr(r, "parent_run_id", None),
        root_run_id=getattr(r, "root_run_id", None) or r.id,
        blocked_reason=getattr(r, "blocked_reason", None),
        current_step_order=getattr(r, "current_step_order", 0),
        retry_count=getattr(r, "retry_count", 0),
        started_at=getattr(r, "started_at", None),
        finished_at=getattr(r, "finished_at", None),
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


def _step_response(s: StepModel) -> StepResponse:
    output_data = s.output_data if isinstance(s.output_data, dict) else {}
    output_summary = getattr(s, "output_summary", "") or ""
    if not output_summary and isinstance(output_data.get("content"), str):
        output_summary = str(output_data.get("content"))[:500]
    failure_reason = getattr(s, "failure_reason", None) or s.error
    return StepResponse(
        id=s.id,
        agent_name=s.agent_name,
        instruction=s.instruction,
        status=s.status,
        order=s.order,
        title=getattr(s, "title", ""),
        duration_ms=getattr(s, "duration_ms", 0),
        validation_status=getattr(s, "validation_status", ""),
        output_summary=output_summary,
        failure_reason=failure_reason,
        started_at=s.started_at,
        completed_at=s.completed_at,
    )


@router.post("", response_model=RunResponse, status_code=201)
async def create_run(
    body: CreateRunRequest,
    db: AsyncSession = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
    dispatcher: Callable[[str], None] = Depends(get_run_dispatcher),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> RunResponse:
    parent_run: RunModel | None = None
    effective_workspace_id = tenant_context.tenant_id if tenant_context else body.workspace_id
    if body.parent_run_id:
        parent_run = await _get_run_or_404(body.parent_run_id, db, tenant_context)
        if effective_workspace_id and parent_run.workspace_id != effective_workspace_id:
            raise HTTPException(
                status_code=400,
                detail="Child run workspace must match parent run workspace",
            )
        effective_workspace_id = effective_workspace_id or parent_run.workspace_id

    registry = AgentRegistryService(db)
    workspace_filter = effective_workspace_id
    agents = await registry.list_runtime_agents(
        enabled_only=True,
        workspace_id=workspace_filter,
    )
    if workspace_filter and not agents:
        agents = await registry.list_runtime_agents(
            enabled_only=True,
            workspace_id=None,
        )
    agents_map = {a.name: a for a in agents}

    requested_agent = body.agent.strip() if body.agent else None
    task_intent = classify_task_intent(body.user_task)

    # Pick target execution agent
    if requested_agent:
        if requested_agent not in agents_map:
            raise HTTPException(status_code=400, detail=f"Agent '{requested_agent}' not found")
        agent_name = requested_agent
    elif agents:
        agent_name = _select_default_execution_agent(agents, task_intent=task_intent)
    else:
        raise HTTPException(status_code=400, detail="No enabled agents available in database")

    execution_mode = _resolve_execution_mode(body=body, requested_agent=requested_agent)
    required_pre_analysis = _required_pre_analysis_agents(agent_name) if execution_mode == "auto" else []
    if execution_mode == "auto":
        missing_pre_analysis = [name for name in required_pre_analysis if name not in agents_map]
        if missing_pre_analysis:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Missing required pre-analysis agents: "
                    + ", ".join(missing_pre_analysis)
                ),
            )

    if body.idempotency_key:
        stmt = select(RunModel).where(RunModel.idempotency_key == body.idempotency_key)
        if effective_workspace_id:
            stmt = stmt.where(RunModel.workspace_id == effective_workspace_id)
        existing = await db.execute(stmt)
        run = existing.scalar_one_or_none()
        if run:
            return _run_response(run)

    run_id = str(uuid.uuid4())
    step_id = str(uuid.uuid4())
    effective_user_task, execution_context = await _prepare_run_bootstrap(
        body=body,
        db=db,
        run_id=run_id,
        first_step_id=step_id,
        workspace_id=effective_workspace_id,
    )
    execution_context.update(_build_available_agents_context(agents))

    run_config = dict(body.config or {})
    run_config.setdefault("task_intent", task_intent)
    if body.autonomy_mode:
        run_config["autonomy_mode"] = body.autonomy_mode
    if allows_validation_without_implementation(body.user_task):
        run_config.setdefault("allow_validation_without_implementation", True)

    planning_meta: dict[str, object] = {
        "mode": execution_mode,
        "generated": False,
    }

    if execution_mode == "planned":
        planned_steps, planning_meta = await _build_planned_run_steps(
            user_task=effective_user_task,
            agents=agents_map,
            execution_context=execution_context,
            llm=llm,
        )
    else:
        planned_steps = _build_run_steps(
            user_task=effective_user_task,
            target_agent=agent_name,
            execution_context=execution_context,
            execution_mode=execution_mode,
        )

    run = RunModel(
        id=run_id,
        user_task=effective_user_task,
        idempotency_key=body.idempotency_key,
        status=RunStatus.CREATED,
        config={
            **run_config,
            "display_title": _derive_run_display_title(body.user_task, body.input_files),
            "pre_analysis": {
                "enabled": execution_mode == "auto",
                "required_agents": list(required_pre_analysis),
                "selected_execution_agent": agent_name,
                "requested_agent": requested_agent,
            },
            "planning": planning_meta,
            **execution_context,
        },
        workspace_id=effective_workspace_id,
        parent_run_id=parent_run.id if parent_run else None,
        root_run_id=(parent_run.root_run_id or parent_run.id) if parent_run else run_id,
    )
    db.add(run)
    for order, planned_step in enumerate(planned_steps):
        step = StepModel(
            id=step_id if order == 0 else str(uuid.uuid4()),
            run_id=run_id,
            agent_name=planned_step["agent_name"],
            instruction=planned_step["instruction"],
            title=planned_step["title"],
            order=order,
            status=StepStatus.PENDING,
            input_data=planned_step["input_data"],
        )
        db.add(step)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if body.idempotency_key:
            stmt = select(RunModel).where(RunModel.idempotency_key == body.idempotency_key)
            if effective_workspace_id:
                stmt = stmt.where(RunModel.workspace_id == effective_workspace_id)
            existing = await db.execute(stmt)
            run = existing.scalar_one_or_none()
            if run:
                return _run_response(run)
        raise HTTPException(status_code=409, detail="Failed to create run") from exc

    await _queue_run_execution(
        run_id=run_id,
        db=db,
        dispatcher=dispatcher,
        allowed_from={RunStatus.CREATED},
        rollback_to=RunStatus.CREATED,
    )

    await db.refresh(run)

    return _run_response(run)


@router.post("/improve-task", response_model=ImproveTaskResponse)
async def improve_task(
    body: ImproveTaskRequest,
    db: AsyncSession = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> ImproveTaskResponse:
    raw_task = body.task.strip()
    if not raw_task:
        raise HTTPException(status_code=400, detail="Task is required")

    selected_agent = (body.agent or "").strip()
    file_names = [name.strip() for name in body.input_file_names if isinstance(name, str) and name.strip()]
    attachments_line = "\n".join(f"- {name}" for name in file_names[:20]) or "- нет"
    agent_line = selected_agent or "автовыбор"

    system_prompt = (
        "Ты улучшаешь постановку задачи для Agent Orchestrator. "
        "Нужно переписать исходный текст в максимально однозначную, краткую и операционную форму для агента. "
        "Строго сохраняй намерение пользователя и все ограничения. "
        "Никогда не добавляй реализацию, исправления, кодогенерацию или дополнительные шаги, если пользователь их не просил. "
        "Если пользователь явно пишет, что нужны только review/test/analysis и ничего исправлять не нужно, "
        "это должно быть явно зафиксировано в итоговой задаче. "
        "Верни только markdown без пояснений вне результата."
    )
    user_prompt = (
        "Переформулируй задачу для запуска агента.\n\n"
        f"Выбранный агент: {agent_line}\n"
        "Входные файлы:\n"
        f"{attachments_line}\n\n"
        "Сохрани все ограничения пользователя. "
        "Сделай результат в формате:\n"
        "## Цель\n"
        "- ...\n"
        "## Область анализа\n"
        "- ...\n"
        "## Ограничения\n"
        "- ...\n"
        "## Ожидаемый результат\n"
        "- ...\n"
        "## Что не делать\n"
        "- ...\n\n"
        "Если какой-то раздел пуст, всё равно заполни его короткой явной формулировкой.\n\n"
        "Исходная задача:\n"
        f"{raw_task}"
    )

    try:
        improve_model, improve_kwargs = await _resolve_task_improvement_model(
            db=db,
            workspace_id=tenant_context.tenant_id if tenant_context else None,
        )
        response = await llm.complete(
            messages=[
                LLMMessage(role="system", content=system_prompt),
                LLMMessage(role="user", content=user_prompt),
            ],
            model=improve_model,
            temperature=0.1,
            max_tokens=900,
            **improve_kwargs,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to improve task: {exc}") from exc

    improved_task = str(response.content or "").strip().strip("`").strip()
    if not improved_task:
        raise HTTPException(status_code=502, detail="Failed to improve task: empty model response")
    return ImproveTaskResponse(improved_task=improved_task)


async def _resolve_task_improvement_model(
    *,
    db: AsyncSession,
    workspace_id: str | None,
) -> tuple[str, dict[str, str]]:
    provider_service = ProviderService(db)
    provider = await _resolve_task_improvement_provider(
        db=db,
        provider_service=provider_service,
        workspace_id=workspace_id,
    )
    if provider is not None:
        models = await provider_service.list_models(provider.id)
        enabled_models = [model for model in models if model.enabled]
        selected_model = next((model for model in enabled_models if model.is_default), None)
        if selected_model is None and enabled_models:
            selected_model = enabled_models[0]
        if selected_model is None and models:
            selected_model = models[0]

        model_name = _normalize_provider_model_name(
            provider_type=str(provider.type or "").strip(),
            model_name=selected_model.model_name if selected_model else get_settings().default_model,
        )
        kwargs: dict[str, str] = {}
        api_key = ProviderService._resolve_provider_api_key(provider)
        if api_key:
            kwargs["api_key"] = api_key
        if provider.base_url:
            kwargs["api_base"] = provider.base_url
        return model_name, kwargs

    return _normalize_litellm_model_name(get_settings().default_model), {}


async def _resolve_task_improvement_provider(
    *,
    db: AsyncSession,
    provider_service: ProviderService,
    workspace_id: str | None,
):
    if workspace_id:
        workspace = await db.get(WorkspaceModel, workspace_id)
        if workspace and workspace.default_provider_id:
            provider = await provider_service.get(workspace.default_provider_id)
            if provider and provider.enabled:
                return provider

    providers = await provider_service.list_all(enabled_only=True)
    if not providers:
        return None

    return next((provider for provider in providers if provider.is_default), None) or providers[0]


def _normalize_litellm_model_name(model_name: str) -> str:
    normalized = str(model_name or "").strip()
    if not normalized:
        return "gpt-4o-mini"

    known_prefixes = (
        "openai/",
        "anthropic/",
        "openrouter/",
        "ollama/",
        "gemini/",
        "bedrock/",
        "azure/",
        "vertex_ai/",
        "huggingface/",
        "mistral/",
        "groq/",
        "cohere/",
        "deepseek/",
    )
    if normalized.startswith(known_prefixes):
        return normalized
    if ":free" in normalized or normalized.count("/") >= 1:
        return f"openrouter/{normalized}"
    return normalized


def _normalize_provider_model_name(*, provider_type: str, model_name: str) -> str:
    normalized = str(model_name or "").strip()
    if not normalized:
        normalized = "gpt-4o-mini"

    known_prefixes = (
        "openai/",
        "anthropic/",
        "openrouter/",
        "ollama/",
        "gemini/",
        "bedrock/",
        "azure/",
        "vertex_ai/",
        "huggingface/",
        "mistral/",
        "groq/",
        "cohere/",
        "deepseek/",
    )
    if normalized.startswith(known_prefixes):
        return normalized
    if provider_type == "openrouter":
        return f"openrouter/{normalized}"
    if provider_type == "ollama":
        return f"ollama/{normalized}"
    return normalized


def _normalize_agent_name(value: str) -> str:
    return " ".join(value.strip().lower().split())


PRE_ANALYSIS_AGENT_NAMES = {_normalize_agent_name(name) for name in PRE_ANALYSIS_AGENT_SEQUENCE}


def _is_non_execution_agent(name: str) -> bool:
    return _normalize_agent_name(name) in PRE_ANALYSIS_AGENT_NAMES


def _classify_agent_execution_kind(agent_name: str) -> str:
    normalized = _normalize_agent_name(agent_name)
    if any(marker in normalized for marker in ("review", "reviewer")):
        return "review"
    if any(marker in normalized for marker in ("qa", "test", "tester")):
        return "qa"
    if any(marker in normalized for marker in ("developer", "engineer", "implement", "frontend", "backend", "fullstack")):
        return "implementation"
    return "general"


def _select_default_execution_agent(agents: list, *, task_intent: str = "general") -> str:
    if task_intent == "review":
        for agent in agents:
            if not _is_non_execution_agent(agent.name) and _classify_agent_execution_kind(agent.name) == "review":
                return agent.name
    if task_intent == "qa":
        for agent in agents:
            if not _is_non_execution_agent(agent.name) and _classify_agent_execution_kind(agent.name) == "qa":
                return agent.name

    preferred_markers = ("developer", "engineer", "implement", "frontend", "backend", "fullstack")
    fallback_penalties = ("review", "qa", "test")

    for agent in agents:
        normalized = _normalize_agent_name(agent.name)
        if _is_non_execution_agent(agent.name):
            continue
        if any(marker in normalized for marker in preferred_markers):
            return agent.name

    for agent in agents:
        if not _is_non_execution_agent(agent.name):
            normalized = _normalize_agent_name(agent.name)
            if any(marker in normalized for marker in fallback_penalties):
                continue
            return agent.name

    for agent in agents:
        if not _is_non_execution_agent(agent.name):
            return agent.name
    raise HTTPException(
        status_code=400,
        detail=(
            "No enabled execution agents available. "
            "Add at least one non-governance agent or specify the agent explicitly."
        ),
    )


def _required_pre_analysis_agents(target_agent: str) -> list[str]:
    normalized_target = _normalize_agent_name(target_agent)
    required: list[str] = []
    for agent_name in PRE_ANALYSIS_AGENT_SEQUENCE:
        normalized_name = _normalize_agent_name(agent_name)
        if normalized_name == normalized_target:
            required.append(agent_name)
            break
        required.append(agent_name)
    return required


def _resolve_execution_mode(*, body: CreateRunRequest, requested_agent: str | None) -> str:
    mode = str(body.execution_mode or "auto").strip().lower()
    if mode == "planned":
        return "planned"
    if mode != "direct":
        return "auto"
    if not requested_agent:
        raise HTTPException(status_code=400, detail="Direct execution requires an explicitly selected agent")
    return "direct"


def _build_run_steps(
    *,
    user_task: str,
    target_agent: str,
    execution_context: dict[str, object] | None = None,
    execution_mode: str = "auto",
) -> list[dict[str, object]]:
    if execution_mode == "direct":
        return [
            {
                "agent_name": target_agent,
                "title": "Direct Execution",
                "instruction": user_task,
                "input_data": {
                    "phase": "execution",
                    "source_task": user_task,
                    "direct_execution": True,
                    **(execution_context or {}),
                },
            }
        ]

    steps: list[dict[str, object]] = []
    required_pre_analysis = _required_pre_analysis_agents(target_agent)
    base_context = execution_context or {}

    for agent_name in required_pre_analysis:
        steps.append(
            {
                "agent_name": agent_name,
                "title": _pre_analysis_step_title(agent_name),
                "instruction": _pre_analysis_instruction(agent_name, user_task),
                "input_data": {
                    "phase": "pre_analysis",
                    "source_task": user_task,
                    "required_contract": "agent_result_v1",
                    **base_context,
                },
            }
        )

    return steps


async def _build_planned_run_steps(
    *,
    user_task: str,
    agents: dict[str, object],
    execution_context: dict[str, object] | None,
    llm: LLMService,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    planner = PlannerService(llm)
    try:
        plan = await planner.plan(user_task, agents)  # type: ignore[arg-type]
    except PipelineValidationError as exc:
        raise HTTPException(status_code=400, detail={"planner_errors": exc.errors}) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to build planned run: {exc}") from exc

    steps_raw = plan.get("steps", [])
    planned_steps: list[dict[str, object]] = []
    base_context = execution_context or {}
    for index, item in enumerate(steps_raw):
        if not isinstance(item, dict):
            continue
        agent_name = str(item.get("agent_name", "")).strip()
        instruction = str(item.get("instruction", "")).strip()
        if not agent_name or not instruction:
            continue
        input_data = item.get("input_data") if isinstance(item.get("input_data"), dict) else {}
        planned_steps.append(
            {
                "agent_name": agent_name,
                "title": str(item.get("title") or f"Planned Step {index + 1}").strip(),
                "instruction": instruction,
                "input_data": {
                    "phase": "execution",
                    "source_task": user_task,
                    "planned_execution": True,
                    **base_context,
                    **input_data,
                },
            }
        )

    if not planned_steps:
        raise HTTPException(status_code=400, detail="Planner returned no executable steps")

    planning_meta = {
        "mode": "planned",
        "generated": True,
        "pipeline_name": str(plan.get("pipeline_name", "")).strip(),
        "step_count": len(planned_steps),
    }
    return planned_steps, planning_meta


def _pre_analysis_step_title(agent_name: str) -> str:
    if _normalize_agent_name(agent_name) == "business architect":
        return "Business Analysis"
    if _normalize_agent_name(agent_name) == "tech lead":
        return "Technical Analysis"
    return "Pre-analysis"


def _pre_analysis_instruction(agent_name: str, user_task: str) -> str:
    normalized = _normalize_agent_name(agent_name)
    if normalized == "business architect":
        prefix = (
            "Проведи обязательный предварительный бизнес-анализ задачи. "
            "Сформируй структурированный intake, границы задачи, риски, критерии готовности "
            "и передай результат техническому директору строго в JSON-контракте agent_result_v1. "
            "Не переписывай исходную задачу целиком в summary."  # noqa: RUF001
        )
    elif normalized == "tech lead":
        prefix = (
            "На основе исходной задачи и результата Business Architect выполни обязательный "  # noqa: RUF001
            "технический анализ. Определи минимально необходимую стратегию исполнения, "
            "нужен ли один исполнитель или pipeline, и подготовь handoff исполнителю "
            "строго в JSON-контракте agent_result_v1. "
            "Если данных недостаточно, верни blocked/needs_retry и чётко сформулируй, что нужно уточнить."
        )
    else:
        prefix = "Проведи предварительный анализ задачи строго в JSON-контракте agent_result_v1."
    return prefix


def _derive_run_display_title(task_text: str, input_files: list | None = None) -> str:
    task_candidate = (task_text or "").strip()
    if task_candidate:
        normalized = re.sub(r"```[\s\S]*?```", " ", task_candidate)
        normalized = re.sub(r"<[^>]+>", " ", normalized)
        normalized = re.sub(r"`([^`]+)`", r"\1", normalized)
        normalized = re.sub(r"[*_>#-]+", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip(" .:-")
        if normalized:
            return (normalized[:96].rstrip() + "…") if len(normalized) > 96 else normalized

    file_names: list[str] = []
    if input_files:
        for item in input_files[:3]:
            relative_path = getattr(item, "relative_path", None)
            name = relative_path or getattr(item, "name", "")
            if isinstance(name, str) and name.strip():
                file_names.append(name.strip())

    if file_names:
        if len(file_names) == 1:
            candidate = f"Файл: {file_names[0]}"
        else:
            candidate = f"Файлы ({len(input_files or [])}): {', '.join(file_names)}"
        normalized = re.sub(r"```[\s\S]*?```", " ", candidate)
        normalized = re.sub(r"<[^>]+>", " ", normalized)
        normalized = re.sub(r"`([^`]+)`", r"\1", normalized)
        normalized = re.sub(r"[*_>#-]+", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip(" .:-")
        if normalized:
            return (normalized[:96].rstrip() + "…") if len(normalized) > 96 else normalized
    return "Новый запуск"


def _build_available_agents_context(agents: list) -> dict[str, object]:
    available_agents: list[dict[str, object]] = []
    available_execution_agents: list[dict[str, object]] = []

    for agent in agents:
        entry = {
            "key": _agent_context_key(agent),
            "id": getattr(agent, "id", "") or "",
            "name": agent.name,
            "slug": getattr(agent, "slug", None),
            "role": getattr(agent, "role", "") or "",
            "capabilities": list(getattr(agent, "capabilities", []) or []),
            "tags": list(getattr(agent, "tags_json", []) or []),
        }
        available_agents.append(entry)
        if not _is_non_execution_agent(agent.name):
            available_execution_agents.append(entry)

    return {
        "available_agents": available_agents,
        "available_execution_agents": available_execution_agents,
    }


def _agent_context_key(agent: object) -> str:
    slug = str(getattr(agent, "slug", "") or "").strip()
    if slug:
        return slug
    name = str(getattr(agent, "name", "") or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9]+", "-", name).strip("-")
    return normalized or "agent"


async def _prepare_run_bootstrap(
    *,
    body: CreateRunRequest,
    db: AsyncSession,
    run_id: str,
    first_step_id: str,
    workspace_id: str | None,
) -> tuple[str, dict[str, object]]:
    task_text = body.user_task.strip()
    execution_context: dict[str, object] = {}

    input_files = _normalize_input_files(
        body,
        db=db,
        run_id=run_id,
        first_step_id=first_step_id,
    )
    if input_files:
        execution_context["input_files"] = input_files
        task_text = _merge_task_with_input_files(task_text, input_files)

    if body.project_source:
        project_context = await _prepare_project_source(
            body=body,
            db=db,
            run_id=run_id,
            workspace_id=workspace_id,
        )
        execution_context["project_context"] = project_context

    return task_text.strip(), execution_context


def _normalize_input_files(
    body: CreateRunRequest,
    *,
    db: AsyncSession,
    run_id: str,
    first_step_id: str,
) -> list[dict[str, object]]:
    files: list[dict[str, object]] = []
    for item in body.input_files:
        normalized_relative_path = _normalize_input_relative_path(
            raw_path=item.relative_path or item.name,
            fallback_name=item.name,
        )
        if not normalized_relative_path:
            continue
        persisted = _persist_run_input_file(
            run_id=run_id,
            step_id=first_step_id,
            relative_path=normalized_relative_path,
            content=item.content,
        )
        db.add(
            ArtifactModel(
                id=str(uuid.uuid4()),
                run_id=run_id,
                step_id=first_step_id,
                path=persisted,
                mime_type=item.mime_type or "text/plain",
                size_bytes=len(item.content.encode("utf-8")),
                metadata_json={"kind": "run_input"},
                tags=["input"],
            )
        )
        files.append(
            {
                "name": normalized_relative_path.name,
                "relative_path": normalized_relative_path.as_posix(),
                "mime_type": item.mime_type or "text/plain",
                "content": item.content,
                "artifact_path": persisted,
            }
        )
    return files


def _merge_task_with_input_files(task_text: str, input_files: list[dict[str, object]]) -> str:
    sections: list[str] = []
    if task_text:
        sections.append(task_text)
    for file_meta in input_files:
        name = str(file_meta.get("relative_path") or file_meta.get("name") or "").strip()
        content = str(file_meta.get("content", "")).strip()
        if not content:
            continue
        sections.append(f"Вложенный файл `{name}`:\n\n{content}")
    return "\n\n---\n\n".join(section for section in sections if section).strip()


def _persist_run_input_file(
    *,
    run_id: str,
    step_id: str,
    relative_path: PurePosixPath,
    content: str,
) -> str:
    settings = get_settings()
    base_dir = settings.artifacts_dir.resolve()
    relative = Path("runs") / run_id / "inputs" / Path(*relative_path.parts)
    target = (base_dir / relative).resolve()
    if target != base_dir and base_dir not in target.parents:
        raise HTTPException(status_code=400, detail=f"Invalid input path '{relative_path.as_posix()}'")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return str(relative)


def _normalize_input_relative_path(*, raw_path: str, fallback_name: str) -> PurePosixPath | None:
    candidate = str(raw_path or "").replace("\\", "/").strip().strip("/")
    if not candidate:
        candidate = Path(fallback_name).name.strip()
    if not candidate:
        return None

    parts = [part for part in PurePosixPath(candidate).parts if part not in {"", "."}]
    if not parts or any(part == ".." for part in parts):
        raise HTTPException(status_code=400, detail=f"Invalid input relative path '{raw_path or fallback_name}'")

    filename = parts[-1].strip()
    if not filename:
        raise HTTPException(status_code=400, detail="Input file name is required")
    if len(filename) > 255:
        raise HTTPException(status_code=400, detail=f"Input file name is too long: '{filename[:64]}'")
    return PurePosixPath(*parts)


async def _prepare_project_source(
    *,
    body: CreateRunRequest,
    db: AsyncSession,
    run_id: str,
    workspace_id: str | None,
) -> dict[str, object]:
    if not workspace_id:
        raise HTTPException(status_code=400, detail="workspace_id is required for project source")
    workspace = await _get_workspace_or_400(db, workspace_id)
    source = body.project_source
    if not source:
        return {}
    workspace_root = Path(workspace.root_directory).expanduser().resolve()
    if source.type == "local_path":
        resolved = _resolve_workspace_local_path(workspace_root, source.local_path or "", must_exist=True)
        if not resolved.is_dir():
            raise HTTPException(status_code=400, detail="Selected local project path must be a directory")
        return {
            "source_type": "local_path",
            "workspace_id": workspace.id,
            "project_root": str(resolved.relative_to(workspace_root)),
            "working_directory": str(resolved.relative_to(workspace_root)),
        }

    connection = await _get_github_connection_or_400(db, source.connection_id or "")
    repository = str(source.repository_full_name or "").strip()
    local_root = workspace_root / "projects" / repository.replace("/", "__") / run_id
    branch_name = str(source.branch_name or _build_run_branch_name(run_id)).strip()
    await _clone_github_repository(
        connection=connection,
        repository=repository,
        target_dir=local_root,
        branch_name=branch_name,
    )
    return {
        "source_type": "github_repo",
        "workspace_id": workspace.id,
        "repository_full_name": repository,
        "project_root": str(local_root.relative_to(workspace_root)),
        "working_directory": str(local_root.relative_to(workspace_root)),
        "branch_name": branch_name,
        "connection_id": connection.id,
    }


async def _get_workspace_or_400(db: AsyncSession, workspace_id: str) -> WorkspaceModel:
    result = await db.execute(select(WorkspaceModel).where(WorkspaceModel.id == workspace_id))
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status_code=400, detail=f"Workspace '{workspace_id}' not found")
    if not workspace.root_directory:
        raise HTTPException(status_code=400, detail="Workspace has no root_directory configured")
    return workspace


async def _get_github_connection_or_400(db: AsyncSession, connection_id: str) -> GitHubConnectionModel:
    service = GitHubConnectionService(db, get_settings())
    connection = await service.get(connection_id)
    if not connection:
        raise HTTPException(status_code=400, detail="GitHub connection not found")
    return connection


def _resolve_workspace_local_path(workspace_root: Path, raw_path: str, *, must_exist: bool) -> Path:
    candidate = Path((raw_path or "").strip()).expanduser()
    if not candidate.is_absolute():
        candidate = workspace_root / candidate
    resolved = candidate.resolve()
    if resolved != workspace_root and workspace_root not in resolved.parents:
        raise HTTPException(status_code=400, detail="Local project path must stay within workspace root")
    if must_exist and not resolved.exists():
        raise HTTPException(status_code=400, detail=f"Local project path does not exist: {resolved}")
    return resolved


def _build_run_branch_name(run_id: str) -> str:
    return f"ao/run-{run_id.split('-', 1)[0]}"


async def _clone_github_repository(
    *,
    connection: GitHubConnectionModel,
    repository: str,
    target_dir: Path,
    branch_name: str,
) -> None:
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    clone_url = _build_authenticated_clone_url(connection, repository)
    await _run_command(
        ["git", "clone", clone_url, str(target_dir)],
        error_prefix=f"Failed to clone GitHub repository {repository}",
    )
    await _run_command(
        ["git", "-C", str(target_dir), "remote", "set-url", "origin", f"https://github.com/{repository}.git"],
        error_prefix="Failed to sanitize cloned repository remote",
    )
    await _run_command(
        ["git", "-C", str(target_dir), "checkout", "-b", branch_name],
        error_prefix=f"Failed to create work branch '{branch_name}'",
    )


def _build_authenticated_clone_url(connection: GitHubConnectionModel, repository: str) -> str:
    login = quote(connection.login or "oauth", safe="")
    token = quote(connection.access_token, safe="")
    return f"https://{login}:{token}@github.com/{repository}.git"


async def _run_command(args: list[str], *, error_prefix: str) -> None:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    process = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        error_text = stderr.decode("utf-8", errors="replace").strip() or stdout.decode(
            "utf-8",
            errors="replace",
        ).strip()
        raise HTTPException(status_code=400, detail=f"{error_prefix}: {error_text or 'unknown error'}")


@router.get("", response_model=list[RunResponse])
async def list_runs(
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[RunResponse]:
    stmt = select(RunModel).order_by(RunModel.created_at.desc()).offset(offset).limit(limit)
    if status:
        stmt = stmt.where(RunModel.status == status)
    if tenant_context:
        stmt = stmt.where(RunModel.workspace_id == tenant_context.tenant_id)

    result = await db.execute(stmt)
    runs = result.scalars().all()
    return [_run_response(r) for r in runs]


@router.get("/{run_id}", response_model=RunDetailResponse)
async def get_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> RunDetailResponse:
    run = await _get_run_or_404(run_id, db, tenant_context)

    steps_result = await db.execute(
        select(StepModel).where(StepModel.run_id == run_id).order_by(StepModel.order)
    )
    steps = steps_result.scalars().all()

    return RunDetailResponse(
        run=_run_response(run),
        steps=[_step_response(s) for s in steps],
    )


@router.get("/{run_id}/children", response_model=list[RunResponse])
async def get_run_children(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[RunResponse]:
    await _get_run_or_404(run_id, db, tenant_context)
    stmt = select(RunModel).where(RunModel.parent_run_id == run_id).order_by(RunModel.created_at.asc())
    if tenant_context:
        stmt = stmt.where(RunModel.workspace_id == tenant_context.tenant_id)
    result = await db.execute(stmt)
    return [_run_response(run) for run in result.scalars().all()]


@router.get("/{run_id}/tree", response_model=RunTreeResponse)
async def get_run_tree(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> RunTreeResponse:
    run = await _get_run_or_404(run_id, db, tenant_context)
    root_run_id = run.root_run_id or run.id
    stmt = select(RunModel).where(RunModel.root_run_id == root_run_id)
    if tenant_context:
        stmt = stmt.where(RunModel.workspace_id == tenant_context.tenant_id)
    result = await db.execute(stmt.order_by(RunModel.created_at.asc()))
    runs = result.scalars().all()
    return _build_run_tree_response(runs, run_id)


@router.get("/{run_id}/steps", response_model=list[StepResponse])
async def get_run_steps(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[StepResponse]:
    await _get_run_or_404(run_id, db, tenant_context)
    result = await db.execute(
        select(StepModel).where(StepModel.run_id == run_id).order_by(StepModel.order)
    )
    return [_step_response(s) for s in result.scalars().all()]


@router.post("/{run_id}/pause")
async def pause_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> dict:
    run = await _get_run_or_404(run_id, db, tenant_context)
    if run.status != RunStatus.RUNNING:
        raise HTTPException(status_code=400, detail="Run is not running")
    run.status = RunStatus.PAUSED
    await db.commit()
    return {"status": "paused"}


@router.post("/{run_id}/resume")
async def resume_run(
    run_id: str,
    comment: str = "",
    db: AsyncSession = Depends(get_db),
    dispatcher: Callable[[str], None] = Depends(get_run_dispatcher),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> dict:
    run = await _get_run_or_404(run_id, db, tenant_context)
    resumable_statuses = {RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION}
    if run.status not in resumable_statuses:
        raise HTTPException(status_code=400, detail="Run is not waiting to be resumed")

    comment = comment.strip()
    config = run.config if isinstance(run.config, dict) else {}
    if comment:
        history = config.get("clarifications")
        clarifications = history if isinstance(history, list) else []
        clarifications.append(
            {
                "comment": comment,
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        config["clarifications"] = clarifications[-20:]
        pending_stmt = (
            select(StepModel)
            .where(StepModel.run_id == run_id, StepModel.status == StepStatus.PENDING)
            .order_by(StepModel.order.asc())
            .limit(1)
        )
        pending_step = (await db.execute(pending_stmt)).scalar_one_or_none()
        if pending_step:
            input_data = pending_step.input_data if isinstance(pending_step.input_data, dict) else {}
            step_clarifications = input_data.get("user_clarifications")
            comments = step_clarifications if isinstance(step_clarifications, list) else []
            comments.append(comment)
            input_data["user_clarifications"] = comments[-10:]
            pending_step.input_data = {**input_data}
            flag_modified(pending_step, "input_data")
        run.config = {**config}
        flag_modified(run, "config")

    run.blocked_reason = None
    await db.commit()

    await _queue_run_execution(
        run_id=run_id,
        db=db,
        dispatcher=dispatcher,
        allowed_from=resumable_statuses,
        rollback_to=RunStatus.NEEDS_CLARIFICATION if run.status == RunStatus.NEEDS_CLARIFICATION else RunStatus.PAUSED,
    )

    return {"status": "queued"}


@router.post("/{run_id}/cancel")
async def cancel_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> dict:
    run = await _get_run_or_404(run_id, db, tenant_context)
    if run.status in (RunStatus.COMPLETED, RunStatus.CANCELLED):
        raise HTTPException(status_code=400, detail=f"Run is already {run.status}")
    run.status = RunStatus.CANCELLED
    await db.commit()
    return {"status": "cancelled"}


@router.post("/{run_id}/retry", response_model=RunResponse)
async def retry_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    dispatcher: Callable[[str], None] = Depends(get_run_dispatcher),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> RunResponse:
    """Retry a failed run by resetting its failed step and re-running."""
    run = await _get_run_or_404(run_id, db, tenant_context)
    if run.status != RunStatus.FAILED:
        raise HTTPException(status_code=400, detail="Only failed runs can be retried")
    # Reset failed steps to pending
    result = await db.execute(
        select(StepModel)
        .where(StepModel.run_id == run_id, StepModel.status == StepStatus.FAILED)
    )
    for step in result.scalars().all():
        step.status = StepStatus.PENDING
        step.error = None
        step.failure_reason = None
        step.retry_count = (step.retry_count or 0) + 1
    run.status = RunStatus.CREATED
    run.error = None
    run.retry_count = (run.retry_count or 0) + 1
    await db.commit()

    await _queue_run_execution(
        run_id=run_id,
        db=db,
        dispatcher=dispatcher,
        allowed_from={RunStatus.CREATED},
        rollback_to=RunStatus.FAILED,
    )

    await db.refresh(run)
    return _run_response(run)


@router.post("/{run_id}/steps/{step_id}/retry", response_model=RunResponse)
async def retry_run_step(
    run_id: str,
    step_id: str,
    db: AsyncSession = Depends(get_db),
    dispatcher: Callable[[str], None] = Depends(get_run_dispatcher),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> RunResponse:
    """Retry a failed step and continue the run from that point."""
    run = await _get_run_or_404(run_id, db, tenant_context)
    if run.status != RunStatus.FAILED:
        raise HTTPException(status_code=400, detail="Only failed runs can retry a step")

    step = await db.get(StepModel, step_id)
    if not step or step.run_id != run_id:
        raise HTTPException(status_code=404, detail="Step not found")
    if step.status != StepStatus.FAILED:
        raise HTTPException(status_code=400, detail="Only failed steps can be retried")

    result = await db.execute(
        select(StepModel)
        .where(StepModel.run_id == run_id, StepModel.order >= step.order)
        .order_by(StepModel.order.asc())
    )
    for current_step in result.scalars().all():
        if current_step.status == StepStatus.COMPLETED:
            continue
        if current_step.id == step.id:
            current_step.retry_count = (current_step.retry_count or 0) + 1
        current_step.status = StepStatus.PENDING
        current_step.error = None
        current_step.failure_reason = None
        current_step.output_summary = ""
        current_step.output_data = {}
        current_step.validation_status = ""
        current_step.duration_ms = 0
        current_step.started_at = None
        current_step.completed_at = None
        flag_modified(current_step, "output_data")

    run.status = RunStatus.CREATED
    run.error = None
    run.blocked_reason = None
    run.finished_at = None
    run.current_step_order = step.order
    run.retry_count = (run.retry_count or 0) + 1
    await db.commit()

    await _queue_run_execution(
        run_id=run_id,
        db=db,
        dispatcher=dispatcher,
        allowed_from={RunStatus.CREATED},
        rollback_to=RunStatus.FAILED,
    )

    await db.refresh(run)
    return _run_response(run)


@router.post("/{run_id}/replan", response_model=RunResponse)
async def replan_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> RunResponse:
    """Replan a run by clearing all steps and resetting to CREATED status."""
    run = await _get_run_or_404(run_id, db, tenant_context)
    if run.status in (RunStatus.RUNNING,):
        raise HTTPException(status_code=400, detail="Cannot replan a running run")
    # Remove all existing steps
    result = await db.execute(select(StepModel).where(StepModel.run_id == run_id))
    for step in result.scalars().all():
        await db.delete(step)
    run.status = RunStatus.CREATED
    run.error = None
    run.pipeline = None
    await db.commit()
    await db.refresh(run)
    return _run_response(run)


@router.get("/{run_id}/events", response_model=list[EventResponse])
async def get_run_events(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[EventResponse]:
    await _get_run_or_404(run_id, db, tenant_context)
    result = await db.execute(
        select(EventModel).where(EventModel.run_id == run_id).order_by(EventModel.timestamp)
    )
    events = result.scalars().all()
    return [
        EventResponse(
            id=e.id,
            event_type=e.event_type,
            run_id=e.run_id,
            step_id=e.step_id,
            payload=e.payload or {},
            timestamp=e.timestamp,
        )
        for e in events
    ]


@router.get("/{run_id}/logs", response_model=list[LogEventResponse])
async def get_run_logs(
    run_id: str,
    level: str | None = None,
    step_id: str | None = None,
    event_type: str | None = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[LogEventResponse]:
    await _get_run_or_404(run_id, db, tenant_context)
    stmt = (
        select(LogEventModel)
        .where(LogEventModel.run_id == run_id)
        .order_by(LogEventModel.created_at)
        .limit(limit)
    )
    if level:
        stmt = stmt.where(LogEventModel.level == level)
    if step_id:
        stmt = stmt.where(LogEventModel.step_id == step_id)
    if event_type:
        stmt = stmt.where(LogEventModel.event_type == event_type)

    result = await db.execute(stmt)
    return [
        LogEventResponse(
            id=le.id,
            run_id=le.run_id,
            step_id=le.step_id,
            agent_id=le.agent_id,
            level=le.level,
            event_type=le.event_type,
            message=le.message,
            payload_json=le.payload_json or {},
            created_at=le.created_at,
        )
        for le in result.scalars().all()
    ]


@router.get("/{run_id}/artifacts", response_model=list[ArtifactResponse])
async def get_run_artifacts(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[ArtifactResponse]:
    await _get_run_or_404(run_id, db, tenant_context)
    result = await db.execute(
        select(ArtifactModel)
        .where(ArtifactModel.run_id == run_id)
        .order_by(ArtifactModel.created_at)
    )
    return [
        ArtifactResponse(
            id=a.id,
            step_id=a.step_id,
            run_id=a.run_id,
            path=a.path,
            checksum=a.checksum,
            mime_type=a.mime_type,
            size_bytes=a.size_bytes,
            tags=a.tags or [],
            created_at=a.created_at,
        )
        for a in result.scalars().all()
    ]


@router.get("/{run_id}/artifacts/{artifact_id}/content", response_model=ArtifactContentResponse)
async def get_run_artifact_content(
    run_id: str,
    artifact_id: str,
    max_chars: int = 200_000,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> ArtifactContentResponse:
    await _get_run_or_404(run_id, db, tenant_context)
    if max_chars < 1:
        raise HTTPException(status_code=400, detail="max_chars must be greater than 0")

    artifact = await _get_artifact_or_404(run_id, artifact_id, db)
    content = await _resolve_artifact_content(artifact, db)
    if content is None:
        raise HTTPException(status_code=404, detail="Artifact content is not available")

    truncated = len(content) > max_chars
    if truncated:
        content = content[:max_chars]

    return ArtifactContentResponse(
        id=artifact.id,
        step_id=artifact.step_id,
        run_id=artifact.run_id,
        path=artifact.path,
        mime_type=artifact.mime_type,
        size_bytes=artifact.size_bytes,
        content=content,
        truncated=truncated,
    )


@router.get("/{run_id}/artifacts/{artifact_id}/download")
async def download_run_artifact(
    run_id: str,
    artifact_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> Response:
    await _get_run_or_404(run_id, db, tenant_context)
    artifact = await _get_artifact_or_404(run_id, artifact_id, db)
    content = await _resolve_artifact_content(artifact, db)
    if content is None:
        raise HTTPException(status_code=404, detail="Artifact content is not available")

    filename = Path(artifact.path).name or f"{artifact.id}.txt"
    mime_type = artifact.mime_type or "text/plain"
    return Response(
        content=content.encode("utf-8"),
        media_type=mime_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{run_id}/usage", response_model=UsageResponse)
async def get_run_usage(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> UsageResponse:
    await _get_run_or_404(run_id, db, tenant_context)
    result = await db.execute(
        select(LedgerEventModel).where(LedgerEventModel.run_id == run_id)
    )
    ledger_events = result.scalars().all()

    total_in = sum(e.tokens_in or 0 for e in ledger_events)
    total_out = sum(e.tokens_out or 0 for e in ledger_events)
    total_cost = sum(e.cost or 0.0 for e in ledger_events)

    steps = [
        {
            "step_id": e.step_id,
            "model": e.model,
            "tokens_in": e.tokens_in,
            "tokens_out": e.tokens_out,
            "cost": e.cost,
        }
        for e in ledger_events
    ]

    return UsageResponse(
        run_id=run_id,
        total_tokens_in=total_in,
        total_tokens_out=total_out,
        total_cost=total_cost,
        steps=steps,
    )


async def _get_run_or_404(
    run_id: str,
    db: AsyncSession,
    tenant_context: TenantContext | None = None,
) -> RunModel:
    stmt = select(RunModel).where(RunModel.id == run_id)
    if tenant_context:
        stmt = stmt.where(RunModel.workspace_id == tenant_context.tenant_id)
    result = await db.execute(stmt)
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


def _build_run_tree_response(runs: list[RunModel], root_run_id: str) -> RunTreeResponse:
    runs_by_id = {run.id: run for run in runs}
    children_by_parent: dict[str, list[RunModel]] = {}

    for run in runs:
        if run.parent_run_id:
            children_by_parent.setdefault(run.parent_run_id, []).append(run)

    if root_run_id not in runs_by_id:
        raise HTTPException(status_code=404, detail="Run not found")

    leaf_runs = 0
    max_depth = 0
    statuses: dict[str, int] = {}

    def build_node(run: RunModel, depth: int) -> RunTreeNodeResponse:
        nonlocal leaf_runs, max_depth
        max_depth = max(max_depth, depth)
        statuses[run.status] = statuses.get(run.status, 0) + 1
        children = sorted(
            children_by_parent.get(run.id, []),
            key=lambda child: (child.created_at or run.created_at, child.id),
        )
        if not children:
            leaf_runs += 1
        return RunTreeNodeResponse(
            id=run.id,
            user_task=run.user_task,
            status=run.status,
            workspace_id=run.workspace_id,
            parent_run_id=run.parent_run_id,
            root_run_id=run.root_run_id or run.id,
            created_at=run.created_at,
            updated_at=run.updated_at,
            children=[build_node(child, depth + 1) for child in children],
        )

    return RunTreeResponse(
        root=build_node(runs_by_id[root_run_id], 0),
        summary=RunTreeSummaryResponse(
            total_runs=len(runs),
            leaf_runs=leaf_runs,
            max_depth=max_depth,
            statuses=statuses,
        ),
    )


async def _get_artifact_or_404(
    run_id: str,
    artifact_id: str,
    db: AsyncSession,
) -> ArtifactModel:
    result = await db.execute(
        select(ArtifactModel).where(
            ArtifactModel.id == artifact_id,
            ArtifactModel.run_id == run_id,
        )
    )
    artifact = result.scalar_one_or_none()
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return artifact


async def _resolve_artifact_content(
    artifact: ArtifactModel,
    db: AsyncSession,
) -> str | None:
    file_path = _resolve_artifact_path(artifact.path)
    if file_path:
        try:
            return file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return file_path.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            pass

    result = await db.execute(
        select(StepModel).where(
            StepModel.id == artifact.step_id,
            StepModel.run_id == artifact.run_id,
        )
    )
    step = result.scalar_one_or_none()
    if step:
        output_data = step.output_data or {}
        content = output_data.get("content") if isinstance(output_data, dict) else None
        if isinstance(content, str) and content:
            return content
        if isinstance(output_data, dict) and output_data:
            import json

            try:
                return json.dumps(output_data, ensure_ascii=False, indent=2)
            except Exception:
                return str(output_data)

    return None


def _resolve_artifact_path(path: str) -> Path | None:
    # All artifact paths are treated as relative to the orchestrator artifacts directory.
    base_dir = get_settings().artifacts_dir.resolve()
    artifact_path = Path(path)
    if artifact_path.is_absolute():
        return None
    candidate = (base_dir / artifact_path).resolve()
    if not _is_within(candidate, base_dir):
        return None
    if not candidate.is_file():
        return None
    return candidate


def _is_within(path: Path, base_dir: Path) -> bool:
    try:
        path.relative_to(base_dir)
        return True
    except ValueError:
        return False


async def _queue_run_execution(
    run_id: str,
    db: AsyncSession,
    dispatcher: Callable[[str], None],
    allowed_from: set[RunStatus],
    rollback_to: RunStatus,
) -> None:
    """Atomically transition run to READY and dispatch background execution."""
    allowed_values = [status.value for status in allowed_from]

    prepared = await db.execute(
        update(RunModel)
        .where(
            RunModel.id == run_id,
            RunModel.status.in_(allowed_values),
        )
        .values(
            status=RunStatus.READY,
            error=None,
            updated_at=datetime.now(UTC),
        )
        .returning(RunModel.id)
    )
    prepared_id = prepared.scalar_one_or_none()
    if not prepared_id:
        raise HTTPException(status_code=409, detail="Run is already queued or executing")

    await db.commit()

    try:
        dispatcher(run_id)
    except Exception as exc:
        await db.execute(
            update(RunModel)
            .where(RunModel.id == run_id, RunModel.status == RunStatus.READY)
            .values(
                status=rollback_to,
                error=f"dispatch_failed: {exc}",
                updated_at=datetime.now(UTC),
            )
        )
        await db.commit()
        raise HTTPException(status_code=503, detail="Failed to dispatch run execution") from exc


# ── Decision Trace Endpoints ────────────────────────


def _decision_response(d: DecisionTraceModel) -> DecisionTraceResponse:
    return DecisionTraceResponse(
        id=d.id,
        run_id=d.run_id,
        step_id=d.step_id,
        decision_type=d.decision_type,
        summary=d.summary,
        reasoning=d.reasoning,
        alternatives=d.alternatives if isinstance(d.alternatives, list) else [],
        confidence=d.confidence,
        risk_level=d.risk_level,
        context=d.context if isinstance(d.context, dict) else {},
        autonomy_mode=d.autonomy_mode or "assisted",
        created_at=d.created_at,
    )


@router.get("/{run_id}/decisions", response_model=list[DecisionTraceResponse])
async def get_run_decisions(
    run_id: str,
    decision_type: str | None = None,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[DecisionTraceResponse]:
    await _get_run_or_404(run_id, db, tenant_context)
    stmt = (
        select(DecisionTraceModel)
        .where(DecisionTraceModel.run_id == run_id)
        .order_by(DecisionTraceModel.created_at)
    )
    if decision_type:
        stmt = stmt.where(DecisionTraceModel.decision_type == decision_type)
    result = await db.execute(stmt)
    return [_decision_response(d) for d in result.scalars().all()]


@router.get("/{run_id}/summary", response_model=ExecutionSummaryResponse)
async def get_run_summary(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> ExecutionSummaryResponse:
    run = await _get_run_or_404(run_id, db, tenant_context)

    result = await db.execute(
        select(DecisionTraceModel)
        .where(DecisionTraceModel.run_id == run_id)
        .order_by(DecisionTraceModel.created_at)
    )
    decisions = result.scalars().all()

    # Build plan summary from interpretation + pipeline decisions
    plan_parts: list[str] = []
    for d in decisions:
        if d.decision_type in ("task_interpretation", "pipeline_generation"):
            plan_parts.append(d.summary)

    # Key decisions: all with risk_level >= medium
    key_risk_levels = {"medium", "high", "critical"}
    key_decisions = [
        _decision_response(d)
        for d in decisions
        if d.risk_level in key_risk_levels
    ]

    # Risks from high/critical decisions
    risks = [
        d.summary
        for d in decisions
        if d.risk_level in ("high", "critical")
    ]

    # Result from completion assessment or run status
    result_summary = str(run.status)
    for d in reversed(decisions):
        if d.decision_type == "completion_assessment":
            result_summary = d.summary
            break

    return ExecutionSummaryResponse(
        run_id=run_id,
        goal=run.user_task,
        plan_summary="; ".join(plan_parts) if plan_parts else "",
        key_decisions=key_decisions,
        risks=risks,
        result_summary=result_summary,
    )
