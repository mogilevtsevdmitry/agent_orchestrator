"""Pipeline definition and graph-run endpoints."""
# ruff: noqa: B008,TC001,TC002,TC003

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db, get_run_dispatcher, get_tenant_context
from apps.api.schemas.requests import CreatePipelineRequest, RunPipelineRequest, UpdatePipelineRequest
from apps.api.schemas.responses import (
    PipelineDefinitionResponse,
    PipelineEdgeResponse,
    PipelineNodeExecutionResponse,
    PipelineNodeResponse,
    PipelineTransitionResponse,
    PipelineValidationResponse,
    RunResponse,
)
from libs.domain.db.models import (
    PipelineNodeExecutionModel,
    PipelineTransitionHistoryModel,
    RunModel,
)
from libs.domain.enums import RunStatus
from libs.domain.task_intent import allows_validation_without_implementation, classify_task_intent
from libs.domain.tenancy import TenantContext
from libs.pipeline.service import PipelineService
from apps.api.routers.runs import _derive_run_display_title, _merge_task_with_input_files, _normalize_input_files

router = APIRouter(prefix="/api/v1/pipelines", tags=["pipelines"])
templates_router = APIRouter(prefix="/api/v1/pipeline-templates", tags=["pipeline-templates"])
pipeline_runs_router = APIRouter(prefix="/api/v1/pipeline-runs", tags=["pipeline-runs"])


def _run_response(run: RunModel) -> RunResponse:
    config = run.config if isinstance(run.config, dict) else {}
    return RunResponse(
        id=run.id,
        user_task=run.user_task,
        display_title=str(config.get("display_title", "")).strip() or None,
        idempotency_key=getattr(run, "idempotency_key", None),
        status=run.status,
        config=run.config,
        workspace_id=getattr(run, "workspace_id", None),
        blocked_reason=getattr(run, "blocked_reason", None),
        current_step_order=getattr(run, "current_step_order", 0),
        retry_count=getattr(run, "retry_count", 0),
        started_at=getattr(run, "started_at", None),
        finished_at=getattr(run, "finished_at", None),
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def _pipeline_response(payload: dict) -> PipelineDefinitionResponse:
    return PipelineDefinitionResponse(
        id=payload["id"],
        workspace_id=payload["workspace_id"],
        name=payload["name"],
        description=payload["description"],
        version=payload["version"],
        status=payload["status"],
        is_template=payload["is_template"],
        created_by=payload["created_by"],
        created_at=payload["created_at"],
        updated_at=payload["updated_at"],
        nodes=[PipelineNodeResponse(**node) for node in payload["nodes"]],
        edges=[PipelineEdgeResponse(**edge) for edge in payload["edges"]],
        validation=PipelineValidationResponse(**payload["validation"]),
    )


@router.get("", response_model=list[PipelineDefinitionResponse])
async def list_pipelines(
    workspace_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[PipelineDefinitionResponse]:
    svc = PipelineService(db)
    effective_workspace = tenant_context.tenant_id if tenant_context else workspace_id
    definitions = await svc.list_definitions(is_template=False, workspace_id=effective_workspace)
    payloads: list[PipelineDefinitionResponse] = []
    for definition in definitions:
        payloads.append(_pipeline_response(await svc.serialize_definition(definition)))
    return payloads


@router.post("", response_model=PipelineDefinitionResponse, status_code=201)
async def create_pipeline(
    body: CreatePipelineRequest,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> PipelineDefinitionResponse:
    svc = PipelineService(db)
    definition = await svc.create_definition(
        name=body.name,
        description=body.description,
        workspace_id=tenant_context.tenant_id if tenant_context else body.workspace_id,
        status=body.status,
        is_template=body.is_template,
        created_by=body.created_by,
        nodes=[node.model_dump() for node in body.nodes],
        edges=[edge.model_dump() for edge in body.edges],
    )
    return _pipeline_response(await svc.serialize_definition(definition))


@router.get("/{pipeline_id}", response_model=PipelineDefinitionResponse)
async def get_pipeline(
    pipeline_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> PipelineDefinitionResponse:
    svc = PipelineService(db)
    definition = await svc.get_definition(pipeline_id)
    if not definition:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    if tenant_context and definition.workspace_id and definition.workspace_id != tenant_context.tenant_id:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return _pipeline_response(await svc.serialize_definition(definition))


@router.patch("/{pipeline_id}", response_model=PipelineDefinitionResponse)
async def update_pipeline(
    pipeline_id: str,
    body: UpdatePipelineRequest,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> PipelineDefinitionResponse:
    svc = PipelineService(db)
    definition = await svc.get_definition(pipeline_id)
    if not definition:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    if tenant_context and definition.workspace_id and definition.workspace_id != tenant_context.tenant_id:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    updated = await svc.update_definition(
        definition,
        name=body.name,
        description=body.description,
        status=body.status,
        is_template=body.is_template,
        nodes=[node.model_dump() for node in body.nodes] if body.nodes is not None else None,
        edges=[edge.model_dump() for edge in body.edges] if body.edges is not None else None,
    )
    return _pipeline_response(await svc.serialize_definition(updated))


@router.post("/{pipeline_id}/validate", response_model=PipelineValidationResponse)
async def validate_pipeline(
    pipeline_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> PipelineValidationResponse:
    svc = PipelineService(db)
    definition = await svc.get_definition(pipeline_id)
    if not definition:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    if tenant_context and definition.workspace_id and definition.workspace_id != tenant_context.tenant_id:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    payload = await svc.serialize_definition(definition)
    validation = payload["validation"]
    return PipelineValidationResponse(**validation)


@router.post("/{pipeline_id}/run", response_model=RunResponse, status_code=201)
async def run_pipeline(
    pipeline_id: str,
    body: RunPipelineRequest,
    db: AsyncSession = Depends(get_db),
    dispatcher: Callable[[str], None] = Depends(get_run_dispatcher),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> RunResponse:
    svc = PipelineService(db)
    definition = await svc.get_definition(pipeline_id)
    if not definition:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    if tenant_context and definition.workspace_id and definition.workspace_id != tenant_context.tenant_id:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    if body.idempotency_key:
        stmt = select(RunModel).where(RunModel.idempotency_key == body.idempotency_key)
        workspace_filter = tenant_context.tenant_id if tenant_context else definition.workspace_id
        if workspace_filter:
            stmt = stmt.where(RunModel.workspace_id == workspace_filter)
        existing = await db.execute(stmt)
        existing_run = existing.scalar_one_or_none()
        if existing_run:
            return _run_response(existing_run)

    payload = await svc.serialize_definition(definition)
    if not payload["validation"]["valid"]:
        raise HTTPException(status_code=400, detail={"errors": payload["validation"]["errors"]})

    try:
        graph_payload = await svc.build_run_graph_payload(definition)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    run_id = str(uuid.uuid4())
    input_step_id = str(uuid.uuid4())
    input_files = _normalize_input_files(
        body,
        db=db,
        run_id=run_id,
        first_step_id=input_step_id,
    )
    effective_user_task = body.user_task.strip()
    task_intent = classify_task_intent(body.user_task)
    run_config = dict(body.config or {})
    run_config.setdefault("task_intent", task_intent)
    if allows_validation_without_implementation(body.user_task):
        run_config.setdefault("allow_validation_without_implementation", True)
    run_config["display_title"] = _derive_run_display_title(body.user_task, body.input_files)
    if input_files:
        run_config["input_files"] = input_files
        effective_user_task = _merge_task_with_input_files(effective_user_task, input_files)

    run = RunModel(
        id=run_id,
        user_task=effective_user_task,
        idempotency_key=body.idempotency_key,
        status=RunStatus.CREATED,
        pipeline=graph_payload,
        config=run_config,
        workspace_id=tenant_context.tenant_id if tenant_context else definition.workspace_id,
        pipeline_id=definition.id,
    )
    db.add(run)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if body.idempotency_key:
            stmt = select(RunModel).where(RunModel.idempotency_key == body.idempotency_key)
            workspace_filter = tenant_context.tenant_id if tenant_context else definition.workspace_id
            if workspace_filter:
                stmt = stmt.where(RunModel.workspace_id == workspace_filter)
            existing = await db.execute(stmt)
            existing_run = existing.scalar_one_or_none()
            if existing_run:
                return _run_response(existing_run)
        raise HTTPException(status_code=409, detail="Failed to create pipeline run") from exc

    await _queue_run_execution(
        run_id=run.id,
        db=db,
        dispatcher=dispatcher,
        allowed_from={RunStatus.CREATED},
        rollback_to=RunStatus.CREATED,
    )

    await db.refresh(run)
    return _run_response(run)


@router.post("/{pipeline_id}/duplicate", response_model=PipelineDefinitionResponse, status_code=201)
async def duplicate_pipeline(
    pipeline_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> PipelineDefinitionResponse:
    svc = PipelineService(db)
    definition = await svc.get_definition(pipeline_id)
    if not definition:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    if tenant_context and definition.workspace_id and definition.workspace_id != tenant_context.tenant_id:
        raise HTTPException(status_code=404, detail="Pipeline not found")

    copy = await svc.duplicate_definition(definition)
    return _pipeline_response(await svc.serialize_definition(copy))


@templates_router.get("", response_model=list[PipelineDefinitionResponse])
async def list_pipeline_templates(
    workspace_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[PipelineDefinitionResponse]:
    svc = PipelineService(db)
    effective_workspace = tenant_context.tenant_id if tenant_context else workspace_id
    definitions = await svc.list_definitions(is_template=True, workspace_id=effective_workspace)
    return [_pipeline_response(await svc.serialize_definition(definition)) for definition in definitions]


@templates_router.post("", response_model=PipelineDefinitionResponse, status_code=201)
async def create_pipeline_template(
    body: CreatePipelineRequest,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> PipelineDefinitionResponse:
    svc = PipelineService(db)
    definition = await svc.create_definition(
        name=body.name,
        description=body.description,
        workspace_id=tenant_context.tenant_id if tenant_context else body.workspace_id,
        status=body.status,
        is_template=True,
        created_by=body.created_by,
        nodes=[node.model_dump() for node in body.nodes],
        edges=[edge.model_dump() for edge in body.edges],
    )
    return _pipeline_response(await svc.serialize_definition(definition))


@templates_router.post("/{template_id}/use", response_model=PipelineDefinitionResponse, status_code=201)
async def use_pipeline_template(
    template_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> PipelineDefinitionResponse:
    svc = PipelineService(db)
    definition = await svc.get_definition(template_id)
    if not definition or not definition.is_template:
        raise HTTPException(status_code=404, detail="Pipeline template not found")
    if tenant_context and definition.workspace_id and definition.workspace_id != tenant_context.tenant_id:
        raise HTTPException(status_code=404, detail="Pipeline template not found")

    copy = await svc.duplicate_definition(definition, as_template=False)
    return _pipeline_response(await svc.serialize_definition(copy))


@pipeline_runs_router.get("/{run_id}", response_model=RunResponse)
async def get_pipeline_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> RunResponse:
    run = await _get_pipeline_run_or_404(run_id, db, tenant_context)
    return _run_response(run)


@pipeline_runs_router.get("/{run_id}/nodes", response_model=list[PipelineNodeExecutionResponse])
async def get_pipeline_run_nodes(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[PipelineNodeExecutionResponse]:
    await _get_pipeline_run_or_404(run_id, db, tenant_context)
    result = await db.execute(
        select(PipelineNodeExecutionModel)
        .where(PipelineNodeExecutionModel.pipeline_run_id == run_id)
        .order_by(PipelineNodeExecutionModel.created_at.asc())
    )
    return [
        PipelineNodeExecutionResponse(
            id=row.id,
            pipeline_run_id=row.pipeline_run_id,
            node_id=row.node_id,
            agent_id=row.agent_id,
            status=row.status,
            started_at=row.started_at,
            finished_at=row.finished_at,
            input_payload=row.input_payload or {},
            output_payload=row.output_payload or {},
            error_payload=row.error_payload or {},
            retry_count=row.retry_count,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in result.scalars().all()
    ]


@pipeline_runs_router.get("/{run_id}/transitions", response_model=list[PipelineTransitionResponse])
async def get_pipeline_run_transitions(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[PipelineTransitionResponse]:
    await _get_pipeline_run_or_404(run_id, db, tenant_context)
    result = await db.execute(
        select(PipelineTransitionHistoryModel)
        .where(PipelineTransitionHistoryModel.pipeline_run_id == run_id)
        .order_by(PipelineTransitionHistoryModel.created_at.asc())
    )
    return [
        PipelineTransitionResponse(
            id=row.id,
            pipeline_run_id=row.pipeline_run_id,
            edge_id=row.edge_id,
            from_node_id=row.from_node_id,
            to_node_id=row.to_node_id,
            reason=row.reason,
            created_at=row.created_at,
        )
        for row in result.scalars().all()
    ]


@pipeline_runs_router.post("/{run_id}/resume")
async def resume_pipeline_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    dispatcher: Callable[[str], None] = Depends(get_run_dispatcher),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> dict[str, str]:
    run = await _get_pipeline_run_or_404(run_id, db, tenant_context)
    resumable_statuses = {RunStatus.PAUSED, RunStatus.NEEDS_CLARIFICATION}
    if run.status not in resumable_statuses:
        raise HTTPException(status_code=400, detail="Pipeline run is not waiting to be resumed")

    await _queue_run_execution(
        run_id=run.id,
        db=db,
        dispatcher=dispatcher,
        allowed_from=resumable_statuses,
        rollback_to=RunStatus.NEEDS_CLARIFICATION if run.status == RunStatus.NEEDS_CLARIFICATION else RunStatus.PAUSED,
    )
    return {"status": "queued"}


@pipeline_runs_router.post("/{run_id}/cancel")
async def cancel_pipeline_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> dict[str, str]:
    run = await _get_pipeline_run_or_404(run_id, db, tenant_context)
    if run.status in (RunStatus.COMPLETED, RunStatus.CANCELLED):
        raise HTTPException(status_code=400, detail=f"Run is already {run.status}")
    run.status = RunStatus.CANCELLED
    await db.commit()
    return {"status": "cancelled"}


async def _get_pipeline_run_or_404(
    run_id: str,
    db: AsyncSession,
    tenant_context: TenantContext | None,
) -> RunModel:
    stmt = select(RunModel).where(
        RunModel.id == run_id,
        RunModel.pipeline_id.is_not(None),
    )
    if tenant_context:
        stmt = stmt.where(RunModel.workspace_id == tenant_context.tenant_id)
    result = await db.execute(stmt)
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Pipeline run not found")
    return run


async def _queue_run_execution(
    run_id: str,
    db: AsyncSession,
    dispatcher: Callable[[str], None],
    allowed_from: set[RunStatus],
    rollback_to: RunStatus,
) -> None:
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
