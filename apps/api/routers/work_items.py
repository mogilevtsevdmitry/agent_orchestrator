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
from libs.domain.db.models import PermissionProfileModel, RunModel, WorkItemModel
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


def _active_run_statuses() -> set[str]:
    return {"created", "planning", "ready", "running", "paused", "needs_clarification"}


def _orchestration_policy(item: WorkItemModel) -> dict[str, object]:
    metadata = item.metadata_json if isinstance(item.metadata_json, dict) else {}
    policy = metadata.get("orchestration")
    return dict(policy) if isinstance(policy, dict) else {}


def _policy_concurrency_limit(policy: dict[str, object]) -> int:
    raw = policy.get("concurrency_limit", 1)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return 1
    return max(value, 1)


def _policy_requires_quality_gates(policy: dict[str, object]) -> bool:
    gates = policy.get("quality_gates")
    return bool(isinstance(gates, dict) and gates.get("enabled", True))


def _policy_permission_profile_id(policy: dict[str, object]) -> str | None:
    raw = str(policy.get("permission_profile_id", "") or "").strip()
    return raw or None


def _policy_auto_replan_enabled(policy: dict[str, object]) -> bool:
    return bool(
        policy.get("auto_replan_on_blocked")
        or policy.get("auto_replan_on_failed")
        or _policy_on_bucket_starvation(policy) == "replan"
        or _policy_on_approval_rejected(policy) == "replan"
    )


def _policy_on_bucket_starvation(policy: dict[str, object]) -> str:
    val = str(policy.get("on_bucket_starvation", "wait") or "wait").strip().lower()
    return val if val in {"wait", "fail", "replan"} else "wait"


def _policy_on_approval_rejected(policy: dict[str, object]) -> str:
    val = str(policy.get("on_approval_rejected", "block") or "block").strip().lower()
    return val if val in {"block", "fail", "replan"} else "block"


def _policy_queue_name(policy: dict[str, object]) -> str:
    queue_name = str(policy.get("queue", "default") or "default").strip().lower()
    if queue_name not in {"high", "default", "low"}:
        return "default"
    return queue_name


def _policy_positive_int(policy: dict[str, object], key: str, default: int, minimum: int) -> int:
    try:
        value = int(policy.get(key, default))
    except (TypeError, ValueError):
        value = default
    return max(value, minimum)


def _policy_auto_resume_on_approval(policy: dict[str, object]) -> bool:
    if "auto_resume_on_approval" in policy:
        return bool(policy.get("auto_resume_on_approval"))
    return bool(policy.get("permission_profile_id"))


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
    policy = _orchestration_policy(root_item)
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
            linked_run = runs_by_id[item.run_id]
            run_status = _map_run_status_to_work_item_status(str(linked_run.status))
            if _policy_requires_quality_gates(policy) and not _run_has_quality_gates(linked_run):
                run_status = "blocked"
            statuses.append(run_status)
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
    active_runs = 0
    blocked_leaf_items = 0
    runnable_leaf_items = 0
    run_statuses: dict[str, int] = {}
    items_by_id = {item.id: item for item in items}
    policy = _orchestration_policy(root_item)
    concurrency_limit = _policy_concurrency_limit(policy)
    permission_profile_id = _policy_permission_profile_id(policy)
    quality_gates_required = _policy_requires_quality_gates(policy)
    auto_replan_enabled = _policy_auto_replan_enabled(policy)
    replan_work_item_id = None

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
            if item.id != root_item.id and run_status in _active_run_statuses():
                active_runs += 1
        if item.kind == "replan" and item.status not in {"completed", "cancelled"}:
            replan_work_item_id = item.id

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
        active_runs=active_runs,
        concurrency_limit=concurrency_limit,
        permission_profile_id=permission_profile_id,
        quality_gates_required=quality_gates_required,
        auto_replan_enabled=auto_replan_enabled,
        replan_work_item_id=replan_work_item_id,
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


def _run_has_quality_gates(run: RunModel) -> bool:
    config = run.config if isinstance(run.config, dict) else {}
    gates = config.get("quality_gates")
    return bool(isinstance(gates, dict) and gates.get("enabled", True))


def _find_open_replan_item(items: list[WorkItemModel]) -> WorkItemModel | None:
    for item in items:
        if item.kind == "replan" and item.status not in {"completed", "cancelled"}:
            return item
    return None


async def _ensure_permission_profile_exists(
    *,
    profile_id: str | None,
    db: AsyncSession,
) -> None:
    if not profile_id:
        return
    result = await db.execute(
        select(PermissionProfileModel).where(PermissionProfileModel.id == profile_id)
    )
    profile = result.scalar_one_or_none()
    if not profile or not bool(getattr(profile, "enabled", True)):
        raise HTTPException(status_code=400, detail="Configured orchestration permission profile is not available")


async def _has_policy_driven_replan_trigger(
    failing_items: list[WorkItemModel],
    db: AsyncSession,
) -> tuple[bool, list[str]]:
    """Check if any failing run has __starvation_replan__ or __rejection_replan__ flags.

    Returns (should_replan, list_of_trigger_reasons).
    """
    run_ids = [item.run_id for item in failing_items if item.run_id]
    if not run_ids:
        return False, []
    runs = (
        await db.execute(select(RunModel).where(RunModel.id.in_(run_ids)))
    ).scalars().all()
    triggers: list[str] = []
    for run in runs:
        config = run.config if isinstance(run.config, dict) else {}
        if config.get("__starvation_replan__"):
            triggers.append("bucket_starvation")
        if config.get("__rejection_replan__"):
            triggers.append("approval_rejected")
    return bool(triggers), triggers


async def _ensure_replan_work_item(
    *,
    root_item: WorkItemModel,
    items: list[WorkItemModel],
    db: AsyncSession,
) -> WorkItemModel | None:
    policy = _orchestration_policy(root_item)
    auto_on_blocked = bool(policy.get("auto_replan_on_blocked"))
    auto_on_failed = bool(policy.get("auto_replan_on_failed"))
    failing_items = [item for item in items if item.status in {"failed", "blocked"} and item.id != root_item.id]
    if not failing_items:
        return None

    # Check for policy-driven replan triggers (starvation / rejection)
    policy_driven, trigger_reasons = await _has_policy_driven_replan_trigger(failing_items, db)

    if not policy_driven:
        # Fall back to standard auto_replan checks
        has_blocked = any(item.status == "blocked" for item in failing_items)
        has_failed = any(item.status == "failed" for item in failing_items)
        if has_blocked and not has_failed and not auto_on_blocked:
            return None
        if has_failed and not auto_on_failed:
            return None

    existing = _find_open_replan_item(items)
    affected = [item.id for item in failing_items]
    summary = ", ".join(item.title for item in failing_items[:3])

    if policy_driven:
        trigger_str = ", ".join(sorted(set(trigger_reasons)))
        description = (
            f"Policy-driven replan triggered by: {trigger_str}.\n\n"
            f"Affected items: {summary}"
        )
    else:
        description = (
            "Auto-generated replan task because subtree contains blocked/failed items.\n\n"
            f"Affected items: {summary}"
        )

    if existing:
        metadata = existing.metadata_json if isinstance(existing.metadata_json, dict) else {}
        metadata["replan_for"] = affected
        if policy_driven:
            metadata["replan_trigger"] = sorted(set(trigger_reasons))
        existing.metadata_json = metadata
        if existing.status in {"completed", "cancelled"}:
            existing.status = "ready"
        return existing

    replan_metadata: dict[str, object] = {
        "auto_generated": True,
        "replan_for": affected,
        "orchestration": {
            "execution_mode": str(policy.get("replan_execution_mode") or policy.get("execution_mode") or "planned"),
            "agent": policy.get("replan_agent") or policy.get("agent"),
            "concurrency_limit": 1,
            "permission_profile_id": policy.get("permission_profile_id"),
            "quality_gates": policy.get("quality_gates", {}),
        },
    }
    if policy_driven:
        replan_metadata["replan_trigger"] = sorted(set(trigger_reasons))

    item_id = str(uuid.uuid4())
    replan_item = WorkItemModel(
        id=item_id,
        workspace_id=root_item.workspace_id,
        parent_work_item_id=root_item.id,
        root_work_item_id=root_item.root_work_item_id or root_item.id,
        title=f"Replan: {root_item.title}",
        description=description,
        kind="replan",
        status="ready",
        metadata_json=replan_metadata,
    )
    db.add(replan_item)
    await db.flush()
    items.append(replan_item)
    return replan_item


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
    replan_item = await _ensure_replan_work_item(root_item=item, items=items, db=db)
    if updated or replan_item is not None:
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
    await _ensure_replan_work_item(root_item=item, items=items, db=db)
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
    permission_profile_id = _policy_permission_profile_id(orchestration)
    concurrency_limit = _policy_concurrency_limit(orchestration)
    quality_gates = orchestration.get("quality_gates", {}) if isinstance(orchestration.get("quality_gates"), dict) else {}
    queue_policy = {
        "queue": _policy_queue_name(orchestration),
        "bucket": str(orchestration.get("queue_bucket") or f"work-item:{item.id}"),
        "concurrency_limit": concurrency_limit,
        "requeue_delay_seconds": _policy_positive_int(orchestration, "requeue_delay_seconds", 5, 1),
        "lease_ttl_seconds": _policy_positive_int(orchestration, "lease_ttl_seconds", 900, 30),
        "auto_resume_on_approval": _policy_auto_resume_on_approval(orchestration),
        "max_bucket_retries": _policy_positive_int(orchestration, "max_bucket_retries", 20, 1),
        "on_bucket_starvation": _policy_on_bucket_starvation(orchestration),
        "on_approval_rejected": _policy_on_approval_rejected(orchestration),
    }
    await _ensure_permission_profile_exists(profile_id=permission_profile_id, db=db)
    dispatch_impl = dispatcher if body.dispatch_runs else (lambda _run_id: None)

    def deps_satisfied(entry: WorkItemModel) -> bool:
        depends_on = entry.depends_on_json if isinstance(entry.depends_on_json, list) else []
        for dep_id in depends_on:
            dep = items_by_id.get(str(dep_id))
            if not dep or dep.status != "completed":
                return False
        return True

    aggregate_status, updated = await _sync_work_item_subtree_status(root_item=item, items=items, db=db)
    replan_item = await _ensure_replan_work_item(root_item=item, items=items, db=db)
    if replan_item and replan_item.id not in items_by_id:
        items_by_id[replan_item.id] = replan_item
        children_by_parent.setdefault(item.id, []).append(replan_item)

    leaves = [
        entry
        for entry in items
        if (not body.leaf_only or not children_by_parent.get(entry.id))
    ]
    run_ids = [entry.run_id for entry in items if entry.id != item.id and entry.run_id]
    active_runs = 0
    if run_ids:
        runs = (await db.execute(select(RunModel).where(RunModel.id.in_(run_ids)))).scalars().all()
        active_runs = sum(
            1
            for run in runs
            if str(run.status) in _active_run_statuses()
        )
    available_slots = max(concurrency_limit - active_runs, 0)
    runnable = [
        entry
        for entry in leaves
        if not entry.run_id
        and entry.status in {"pending", "ready"}
        and deps_satisfied(entry)
    ][: min(max(int(body.max_runs), 0), available_slots if available_slots > 0 else 0)]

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
                    "permission_profile_id": permission_profile_id,
                    "quality_gates": quality_gates,
                    "queue_policy": queue_policy,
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
        active_runs=summary.active_runs,
        concurrency_limit=summary.concurrency_limit,
        replan_work_item_id=summary.replan_work_item_id,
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
