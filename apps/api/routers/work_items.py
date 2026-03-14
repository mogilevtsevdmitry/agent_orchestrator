"""Work item management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db, get_llm_service, get_run_dispatcher, get_tenant_context
from apps.api.routers.runs import create_run
from apps.api.schemas.requests import CreateRunRequest
from apps.api.schemas.work_items import (
    CreateWorkItemRequest,
    OrchestrateWorkItemRequest,
    OrchestrateWorkItemResponse,
    WorkItemOrchestrationSummaryResponse,
    WorkItemSpawnedRunResponse,
    UpdateWorkItemRequest,
    WorkItemResponse,
    WorkItemTreeNodeResponse,
    WorkItemTreeResponse,
    WorkItemTreeSummaryResponse,
)
from libs.domain.db.models import RunModel, WorkItemModel
from libs.domain.tenancy import TenantContext
from libs.runtime.llm_service import LLMService

router = APIRouter(prefix="/api/v1/work-items", tags=["work-items"])


def _work_item_response(item: WorkItemModel) -> WorkItemResponse:
    depends_on = item.depends_on_json if isinstance(item.depends_on_json, list) else []
    metadata = item.metadata_json if isinstance(item.metadata_json, dict) else {}
    return WorkItemResponse(
        id=item.id,
        workspace_id=item.workspace_id,
        parent_work_item_id=item.parent_work_item_id,
        root_work_item_id=item.root_work_item_id or item.id,
        run_id=item.run_id,
        title=item.title,
        description=item.description,
        kind=item.kind,
        status=item.status,
        depends_on=depends_on,
        metadata=metadata,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _build_work_item_tree(items: list[WorkItemModel], root_item_id: str) -> WorkItemTreeResponse:
    items_by_id = {item.id: item for item in items}
    children_by_parent: dict[str, list[WorkItemModel]] = {}

    for item in items:
        if item.parent_work_item_id:
            children_by_parent.setdefault(item.parent_work_item_id, []).append(item)

    if root_item_id not in items_by_id:
        raise HTTPException(status_code=404, detail="Work item not found")

    leaf_items = 0
    linked_runs = 0
    statuses: dict[str, int] = {}
    kinds: dict[str, int] = {}

    def build_node(item: WorkItemModel) -> WorkItemTreeNodeResponse:
        nonlocal leaf_items, linked_runs
        statuses[item.status] = statuses.get(item.status, 0) + 1
        kinds[item.kind] = kinds.get(item.kind, 0) + 1
        if item.run_id:
            linked_runs += 1
        children = sorted(
            children_by_parent.get(item.id, []),
            key=lambda child: (child.created_at or item.created_at, child.id),
        )
        if not children:
            leaf_items += 1
        node = WorkItemTreeNodeResponse(**_work_item_response(item).model_dump())
        node.children = [build_node(child) for child in children]
        return node

    return WorkItemTreeResponse(
        root=build_node(items_by_id[root_item_id]),
        summary=WorkItemTreeSummaryResponse(
            total_items=len(items),
            leaf_items=leaf_items,
            linked_runs=linked_runs,
            statuses=statuses,
            kinds=kinds,
        ),
    )


def _collect_subtree_items(items: list[WorkItemModel], root_item_id: str) -> list[WorkItemModel]:
    items_by_id = {item.id: item for item in items}
    children_by_parent: dict[str, list[WorkItemModel]] = {}
    for item in items:
        if item.parent_work_item_id:
            children_by_parent.setdefault(item.parent_work_item_id, []).append(item)
    collected: list[WorkItemModel] = []

    def visit(item_id: str) -> None:
        item = items_by_id.get(item_id)
        if not item:
            return
        collected.append(item)
        for child in children_by_parent.get(item_id, []):
            visit(child.id)

    visit(root_item_id)
    return collected


def _map_run_status_to_work_item_status(run_status: str) -> str:
    mapping = {
        "created": "pending",
        "planning": "ready",
        "ready": "ready",
        "running": "in_progress",
        "needs_clarification": "blocked",
        "paused": "blocked",
        "completed": "completed",
        "failed": "failed",
        "cancelled": "cancelled",
    }
    return mapping.get(run_status, "pending")


def _combine_work_item_status(statuses: list[str], fallback: str) -> str:
    if not statuses:
        return fallback
    if any(status == "failed" for status in statuses):
        return "failed"
    if any(status == "blocked" for status in statuses):
        return "blocked"
    if all(status == "cancelled" for status in statuses):
        return "cancelled"
    if any(status == "in_progress" for status in statuses):
        return "in_progress"
    if any(status == "ready" for status in statuses):
        return "ready"
    if all(status == "completed" for status in statuses):
        return "completed"
    if any(status == "pending" for status in statuses):
        return "pending"
    return fallback


async def _sync_work_item_subtree_status(
    *,
    root_item: WorkItemModel,
    items: list[WorkItemModel],
    db: AsyncSession,
) -> tuple[str, int]:
    items_by_id = {item.id: item for item in items}
    children_by_parent: dict[str, list[WorkItemModel]] = {}
    run_ids = [item.run_id for item in items if item.run_id]
    runs_by_id: dict[str, RunModel] = {}
    if run_ids:
        runs = (
            await db.execute(select(RunModel).where(RunModel.id.in_(run_ids)))
        ).scalars().all()
        runs_by_id = {run.id: run for run in runs}
    for item in items:
        if item.parent_work_item_id:
            children_by_parent.setdefault(item.parent_work_item_id, []).append(item)

    updated = 0

    def visit(item: WorkItemModel) -> str:
        nonlocal updated
        child_statuses = [visit(child) for child in children_by_parent.get(item.id, [])]
        statuses = list(child_statuses)
        if item.run_id and item.run_id in runs_by_id:
            statuses.append(_map_run_status_to_work_item_status(str(runs_by_id[item.run_id].status)))
        new_status = _combine_work_item_status(statuses, item.status)
        if new_status != item.status:
            item.status = new_status
            updated += 1
        return new_status

    aggregate_status = visit(root_item)
    return aggregate_status, updated


async def _build_orchestration_summary(
    *,
    root_item: WorkItemModel,
    items: list[WorkItemModel],
    db: AsyncSession,
) -> WorkItemOrchestrationSummaryResponse:
    children_by_parent: dict[str, list[WorkItemModel]] = {}
    work_item_statuses: dict[str, int] = {}
    leaf_items = 0
    linked_runs = 0
    blocked_leaf_items = 0
    runnable_leaf_items = 0
    run_statuses: dict[str, int] = {}
    items_by_id = {item.id: item for item in items}

    run_ids = [item.run_id for item in items if item.run_id]
    runs_by_id: dict[str, RunModel] = {}
    if run_ids:
        runs = (
            await db.execute(select(RunModel).where(RunModel.id.in_(run_ids)))
        ).scalars().all()
        runs_by_id = {run.id: run for run in runs}

    for item in items:
        work_item_statuses[item.status] = work_item_statuses.get(item.status, 0) + 1
        if item.parent_work_item_id:
            children_by_parent.setdefault(item.parent_work_item_id, []).append(item)
        if item.run_id and item.run_id in runs_by_id:
            linked_runs += 1
            run_status = str(runs_by_id[item.run_id].status)
            run_statuses[run_status] = run_statuses.get(run_status, 0) + 1

    def deps_satisfied(item: WorkItemModel) -> bool:
        depends_on = item.depends_on_json if isinstance(item.depends_on_json, list) else []
        for dep_id in depends_on:
            dep = items_by_id.get(str(dep_id))
            if not dep or dep.status != "completed":
                return False
        return True

    aggregate_status = root_item.status
    for item in items:
        is_leaf = not children_by_parent.get(item.id)
        if not is_leaf:
            continue
        leaf_items += 1
        if item.status == "blocked":
            blocked_leaf_items += 1
        if (
            not item.run_id
            and item.status in {"pending", "ready"}
            and deps_satisfied(item)
        ):
            runnable_leaf_items += 1

    return WorkItemOrchestrationSummaryResponse(
        work_item_id=root_item.id,
        aggregate_status=aggregate_status,
        total_items=len(items),
        leaf_items=leaf_items,
        runnable_leaf_items=runnable_leaf_items,
        blocked_leaf_items=blocked_leaf_items,
        linked_runs=linked_runs,
        work_item_statuses=work_item_statuses,
        run_statuses=run_statuses,
    )


def _nearest_parent_run_id(
    *,
    item: WorkItemModel,
    items_by_id: dict[str, WorkItemModel],
) -> str | None:
    current = item.parent_work_item_id
    while current:
        parent = items_by_id.get(current)
        if not parent:
            return None
        if parent.run_id:
            return parent.run_id
        current = parent.parent_work_item_id
    return None


@router.post("", response_model=WorkItemResponse, status_code=201)
async def create_work_item(
    body: CreateWorkItemRequest,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> WorkItemResponse:
    parent_item: WorkItemModel | None = None
    effective_workspace_id = tenant_context.tenant_id if tenant_context else body.workspace_id

    if body.parent_work_item_id:
        parent_item = await _get_work_item_or_404(body.parent_work_item_id, db, tenant_context)
        if effective_workspace_id and parent_item.workspace_id != effective_workspace_id:
            raise HTTPException(
                status_code=400,
                detail="Child work item workspace must match parent work item workspace",
            )
        effective_workspace_id = effective_workspace_id or parent_item.workspace_id

    if body.run_id:
        run = await _get_run_or_404(body.run_id, db, tenant_context)
        if effective_workspace_id and run.workspace_id != effective_workspace_id:
            raise HTTPException(
                status_code=400,
                detail="Work item workspace must match linked run workspace",
            )
        effective_workspace_id = effective_workspace_id or run.workspace_id

    item_id = str(uuid.uuid4())
    item = WorkItemModel(
        id=item_id,
        workspace_id=effective_workspace_id,
        parent_work_item_id=parent_item.id if parent_item else None,
        root_work_item_id=(parent_item.root_work_item_id or parent_item.id) if parent_item else item_id,
        run_id=body.run_id,
        title=body.title,
        description=body.description,
        kind=body.kind,
        status=body.status,
        depends_on_json=list(body.depends_on),
        metadata_json=dict(body.metadata),
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return _work_item_response(item)


@router.get("", response_model=list[WorkItemResponse])
async def list_work_items(
    workspace_id: str | None = None,
    root_work_item_id: str | None = None,
    parent_work_item_id: str | None = None,
    run_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[WorkItemResponse]:
    effective_workspace_id = tenant_context.tenant_id if tenant_context else workspace_id
    stmt = select(WorkItemModel).order_by(WorkItemModel.created_at.asc())
    if effective_workspace_id:
        stmt = stmt.where(WorkItemModel.workspace_id == effective_workspace_id)
    if root_work_item_id:
        stmt = stmt.where(WorkItemModel.root_work_item_id == root_work_item_id)
    if parent_work_item_id:
        stmt = stmt.where(WorkItemModel.parent_work_item_id == parent_work_item_id)
    if run_id:
        stmt = stmt.where(WorkItemModel.run_id == run_id)
    result = await db.execute(stmt)
    return [_work_item_response(item) for item in result.scalars().all()]


@router.get("/{work_item_id}", response_model=WorkItemResponse)
async def get_work_item(
    work_item_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> WorkItemResponse:
    item = await _get_work_item_or_404(work_item_id, db, tenant_context)
    return _work_item_response(item)


@router.get("/{work_item_id}/children", response_model=list[WorkItemResponse])
async def get_work_item_children(
    work_item_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> list[WorkItemResponse]:
    item = await _get_work_item_or_404(work_item_id, db, tenant_context)
    stmt = select(WorkItemModel).where(WorkItemModel.parent_work_item_id == item.id)
    if tenant_context:
        stmt = stmt.where(WorkItemModel.workspace_id == tenant_context.tenant_id)
    result = await db.execute(stmt.order_by(WorkItemModel.created_at.asc()))
    return [_work_item_response(child) for child in result.scalars().all()]


@router.get("/{work_item_id}/tree", response_model=WorkItemTreeResponse)
async def get_work_item_tree(
    work_item_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> WorkItemTreeResponse:
    item = await _get_work_item_or_404(work_item_id, db, tenant_context)
    stmt = select(WorkItemModel).where(
        WorkItemModel.root_work_item_id == (item.root_work_item_id or item.id)
    )
    if tenant_context:
        stmt = stmt.where(WorkItemModel.workspace_id == tenant_context.tenant_id)
    result = await db.execute(stmt.order_by(WorkItemModel.created_at.asc()))
    items = result.scalars().all()
    return _build_work_item_tree(items, work_item_id)


@router.patch("/{work_item_id}", response_model=WorkItemResponse)
async def update_work_item(
    work_item_id: str,
    body: UpdateWorkItemRequest,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> WorkItemResponse:
    item = await _get_work_item_or_404(work_item_id, db, tenant_context)
    changes = body.model_dump(exclude_unset=True)
    if "run_id" in changes and changes["run_id"]:
        run = await _get_run_or_404(changes["run_id"], db, tenant_context)
        if item.workspace_id and run.workspace_id and item.workspace_id != run.workspace_id:
            raise HTTPException(
                status_code=400,
                detail="Work item workspace must match linked run workspace",
            )
        item.run_id = changes["run_id"]
    if "title" in changes:
        item.title = changes["title"]
    if "description" in changes:
        item.description = changes["description"]
    if "kind" in changes:
        item.kind = changes["kind"]
    if "status" in changes:
        item.status = changes["status"]
    if "depends_on" in changes and changes["depends_on"] is not None:
        item.depends_on_json = list(changes["depends_on"])
    if "metadata" in changes and changes["metadata"] is not None:
        item.metadata_json = dict(changes["metadata"])
    await db.commit()
    await db.refresh(item)
    return _work_item_response(item)


@router.get("/{work_item_id}/orchestration", response_model=WorkItemOrchestrationSummaryResponse)
async def get_work_item_orchestration(
    work_item_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> WorkItemOrchestrationSummaryResponse:
    item = await _get_work_item_or_404(work_item_id, db, tenant_context)
    items = await _load_work_item_subtree(item, db, tenant_context)
    aggregate_status, updated = await _sync_work_item_subtree_status(root_item=item, items=items, db=db)
    if updated:
        await db.commit()
        await db.refresh(item)
    summary = await _build_orchestration_summary(root_item=item, items=items, db=db)
    summary.aggregate_status = aggregate_status
    return summary


@router.post("/{work_item_id}/sync-status", response_model=WorkItemOrchestrationSummaryResponse)
async def sync_work_item_status(
    work_item_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> WorkItemOrchestrationSummaryResponse:
    item = await _get_work_item_or_404(work_item_id, db, tenant_context)
    items = await _load_work_item_subtree(item, db, tenant_context)
    aggregate_status, _ = await _sync_work_item_subtree_status(root_item=item, items=items, db=db)
    await db.commit()
    await db.refresh(item)
    summary = await _build_orchestration_summary(root_item=item, items=items, db=db)
    summary.aggregate_status = aggregate_status
    return summary


@router.post("/{work_item_id}/orchestrate", response_model=OrchestrateWorkItemResponse)
async def orchestrate_work_item(
    work_item_id: str,
    body: OrchestrateWorkItemRequest,
    db: AsyncSession = Depends(get_db),
    llm: LLMService = Depends(get_llm_service),
    dispatcher=Depends(get_run_dispatcher),
    tenant_context: TenantContext | None = Depends(get_tenant_context),
) -> OrchestrateWorkItemResponse:
    item = await _get_work_item_or_404(work_item_id, db, tenant_context)
    items = await _load_work_item_subtree(item, db, tenant_context)
    items_by_id = {entry.id: entry for entry in items}
    children_by_parent: dict[str, list[WorkItemModel]] = {}
    for entry in items:
        if entry.parent_work_item_id:
            children_by_parent.setdefault(entry.parent_work_item_id, []).append(entry)

    orchestration = item.metadata_json.get("orchestration", {}) if isinstance(item.metadata_json, dict) else {}
    execution_mode = str(body.execution_mode or orchestration.get("execution_mode") or "direct")
    requested_agent = body.agent or orchestration.get("agent")
    default_run_config = orchestration.get("run_config", {}) if isinstance(orchestration, dict) else {}
    dispatch_impl = dispatcher if body.dispatch_runs else (lambda _run_id: None)

    def deps_satisfied(entry: WorkItemModel) -> bool:
        depends_on = entry.depends_on_json if isinstance(entry.depends_on_json, list) else []
        for dep_id in depends_on:
            dep = items_by_id.get(str(dep_id))
            if not dep or dep.status != "completed":
                return False
        return True

    leaves = [
        entry
        for entry in items
        if (not body.leaf_only or not children_by_parent.get(entry.id))
    ]
    runnable = [
        entry
        for entry in leaves
        if not entry.run_id
        and entry.status in {"pending", "ready"}
        and deps_satisfied(entry)
    ][: max(int(body.max_runs), 0)]

    spawned_runs: list[WorkItemSpawnedRunResponse] = []
    for entry in runnable:
        parent_run_id = _nearest_parent_run_id(item=entry, items_by_id=items_by_id)
        user_task = entry.title.strip()
        if entry.description.strip():
            user_task = f"{user_task}\n\n{entry.description.strip()}"
        run_response = await create_run(
            body=CreateRunRequest(
                user_task=user_task,
                agent=requested_agent,
                execution_mode=execution_mode,  # type: ignore[arg-type]
                workspace_id=entry.workspace_id or item.workspace_id,
                parent_run_id=parent_run_id,
                config={
                    **(default_run_config if isinstance(default_run_config, dict) else {}),
                    **dict(body.config or {}),
                    "work_item_id": entry.id,
                    "work_item_root_id": item.id,
                    "orchestrated": True,
                },
            ),
            db=db,
            llm=llm,
            dispatcher=dispatch_impl,
            tenant_context=tenant_context,
        )
        entry.run_id = run_response.id
        entry.status = _map_run_status_to_work_item_status(run_response.status)
        spawned_runs.append(
            WorkItemSpawnedRunResponse(
                work_item_id=entry.id,
                run_id=run_response.id,
                parent_run_id=run_response.parent_run_id,
                root_run_id=run_response.root_run_id,
                status=run_response.status,
            )
        )

    aggregate_status, updated = await _sync_work_item_subtree_status(root_item=item, items=items, db=db)
    await db.commit()
    if updated:
        await db.refresh(item)
    summary = await _build_orchestration_summary(root_item=item, items=items, db=db)
    return OrchestrateWorkItemResponse(
        root_work_item_id=item.id,
        aggregate_status=aggregate_status,
        runnable_leaf_items=summary.runnable_leaf_items,
        spawned_runs=spawned_runs,
        synced_items=updated,
    )


async def _get_work_item_or_404(
    work_item_id: str,
    db: AsyncSession,
    tenant_context: TenantContext | None = None,
) -> WorkItemModel:
    stmt = select(WorkItemModel).where(WorkItemModel.id == work_item_id)
    if tenant_context:
        stmt = stmt.where(WorkItemModel.workspace_id == tenant_context.tenant_id)
    result = await db.execute(stmt)
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Work item not found")
    return item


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


async def _load_work_item_subtree(
    item: WorkItemModel,
    db: AsyncSession,
    tenant_context: TenantContext | None = None,
) -> list[WorkItemModel]:
    stmt = select(WorkItemModel).where(
        WorkItemModel.root_work_item_id == (item.root_work_item_id or item.id)
    )
    if tenant_context:
        stmt = stmt.where(WorkItemModel.workspace_id == tenant_context.tenant_id)
    result = await db.execute(stmt.order_by(WorkItemModel.created_at.asc()))
    items = result.scalars().all()
    return _collect_subtree_items(items, item.id)
