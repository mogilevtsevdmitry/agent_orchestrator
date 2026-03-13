"""Work item management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db, get_tenant_context
from apps.api.schemas.work_items import (
    CreateWorkItemRequest,
    UpdateWorkItemRequest,
    WorkItemResponse,
    WorkItemTreeNodeResponse,
    WorkItemTreeResponse,
    WorkItemTreeSummaryResponse,
)
from libs.domain.db.models import RunModel, WorkItemModel
from libs.domain.tenancy import TenantContext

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
