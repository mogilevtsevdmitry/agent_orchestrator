"""Approval gate endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db, get_run_dispatcher
from apps.api.schemas.requests import ApprovalDecision
from apps.api.schemas.responses import ApprovalResponse
from libs.domain.db.models import ApprovalModel, RunModel
from libs.domain.enums import ApprovalStatus, RunStatus
from libs.engine.approval import ApprovalService
from libs.runtime.queue_policy import resolve_run_queue_policy

router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])


@router.get("", response_model=list[ApprovalResponse])
async def list_approvals(
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[ApprovalResponse]:
    stmt = select(ApprovalModel)
    if status:
        stmt = stmt.where(ApprovalModel.status == status)
    result = await db.execute(stmt)
    approvals = result.scalars().all()

    return [_to_response(a) for a in approvals]


@router.post("/{approval_id}/approve", response_model=ApprovalResponse)
async def approve(
    approval_id: str,
    body: ApprovalDecision,
    db: AsyncSession = Depends(get_db),
    dispatcher=Depends(get_run_dispatcher),
) -> ApprovalResponse:
    svc = ApprovalService(db)
    approval = await svc.approve(approval_id, reviewer=body.reviewer, comment=body.comment)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    await _auto_resume_run_after_approval(approval=approval, db=db, dispatcher=dispatcher)
    await db.commit()
    return _to_response(approval)


@router.post("/{approval_id}/reject", response_model=ApprovalResponse)
async def reject(
    approval_id: str,
    body: ApprovalDecision,
    db: AsyncSession = Depends(get_db),
) -> ApprovalResponse:
    svc = ApprovalService(db)
    approval = await svc.reject(approval_id, reviewer=body.reviewer, reason=body.comment)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    await _handle_rejection_policy(approval=approval, db=db)
    await db.commit()
    return _to_response(approval)


def _to_response(a: ApprovalModel) -> ApprovalResponse:
    return ApprovalResponse(
        id=a.id,
        step_id=a.step_id,
        run_id=a.run_id,
        status=a.status,
        reviewer=a.reviewer,
        comment=a.comment,
        decided_at=a.decided_at,
        expires_at=a.expires_at,
    )


async def _handle_rejection_policy(
    *,
    approval: ApprovalModel,
    db: AsyncSession,
) -> None:
    """On rejection, check on_approval_rejected policy to fail/replan the run."""
    run = await db.get(RunModel, approval.run_id)
    if run is None or str(run.status) != RunStatus.PAUSED:
        return
    config = run.config if isinstance(run.config, dict) else {}
    policy = resolve_run_queue_policy(config)
    if policy.on_approval_rejected not in ("fail", "replan"):
        return
    run.status = RunStatus.FAILED
    reason = approval.comment or "no reason provided"
    run.error = f"approval_rejected: {reason}"[:2000]
    run.blocked_reason = None
    if policy.on_approval_rejected == "replan":
        run.config = {**config, "__rejection_replan__": True}
    await db.flush()


async def _auto_resume_run_after_approval(
    *,
    approval: ApprovalModel,
    db: AsyncSession,
    dispatcher,
) -> None:
    run = await db.get(RunModel, approval.run_id)
    if run is None or str(run.status) != RunStatus.PAUSED:
        return
    config = run.config if isinstance(run.config, dict) else {}
    policy = resolve_run_queue_policy(config)
    if not policy.auto_resume_on_approval:
        return
    run.status = RunStatus.READY
    run.blocked_reason = None
    run.error = None
    await db.flush()
    try:
        dispatcher(run.id)
    except Exception as exc:
        run.status = RunStatus.PAUSED
        run.blocked_reason = f"dispatch_failed: {exc}"
        raise HTTPException(status_code=503, detail="Failed to dispatch approved run") from exc
