"""Approval gate endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db
from apps.api.schemas.requests import ApprovalDecision
from apps.api.schemas.responses import ApprovalResponse
from libs.domain.db.models import ApprovalModel
from libs.domain.enums import ApprovalStatus
from libs.engine.approval import ApprovalService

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
) -> ApprovalResponse:
    svc = ApprovalService(db)
    approval = await svc.approve(approval_id, reviewer=body.reviewer, comment=body.comment)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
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
