"""Approval gates for human-in-the-loop steps."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import ApprovalModel
from libs.domain.enums import ApprovalStatus


class ApprovalService:
    """Manages approval gates."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_approval(
        self,
        step_id: str,
        run_id: str,
        *,
        agent_id: str | None = None,
        approval_type: str = "",
        request_payload: dict | None = None,
        ttl_seconds: int = 86400,
    ) -> ApprovalModel:
        """Create a pending approval for a step."""
        import uuid

        expires_at = datetime.now(UTC).replace(microsecond=0)
        from datetime import timedelta

        expires_at += timedelta(seconds=ttl_seconds)

        approval = ApprovalModel(
            id=str(uuid.uuid4()),
            step_id=step_id,
            run_id=run_id,
            agent_id=agent_id,
            approval_type=approval_type,
            request_payload=request_payload or {},
            status=ApprovalStatus.PENDING,
            expires_at=expires_at,
        )
        self.session.add(approval)
        await self.session.flush()
        return approval

    async def approve(
        self,
        approval_id: str,
        reviewer: str = "",
        comment: str = "",
    ) -> ApprovalModel | None:
        """Approve a pending approval."""
        approval = await self._get(approval_id)
        if not approval:
            return None

        if approval.status != ApprovalStatus.PENDING:
            return approval

        # Check expiration
        if approval.expires_at and datetime.now(UTC) > approval.expires_at:
            approval.status = ApprovalStatus.EXPIRED
            await self.session.flush()
            return approval

        approval.status = ApprovalStatus.APPROVED
        approval.reviewer = reviewer
        approval.comment = comment
        approval.decided_at = datetime.now(UTC)
        await self.session.flush()
        return approval

    async def reject(
        self,
        approval_id: str,
        reviewer: str = "",
        reason: str = "",
    ) -> ApprovalModel | None:
        """Reject a pending approval."""
        approval = await self._get(approval_id)
        if not approval:
            return None

        if approval.status != ApprovalStatus.PENDING:
            return approval

        approval.status = ApprovalStatus.REJECTED
        approval.reviewer = reviewer
        approval.comment = reason
        approval.decided_at = datetime.now(UTC)
        await self.session.flush()
        return approval

    async def list_pending(self, run_id: str | None = None) -> list[ApprovalModel]:
        """List pending approvals."""
        stmt = select(ApprovalModel).where(ApprovalModel.status == ApprovalStatus.PENDING)
        if run_id:
            stmt = stmt.where(ApprovalModel.run_id == run_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def expire_overdue(self) -> int:
        """Mark expired approvals. Returns count of expired."""
        stmt = select(ApprovalModel).where(
            ApprovalModel.status == ApprovalStatus.PENDING,
            ApprovalModel.expires_at <= datetime.now(UTC),
        )
        result = await self.session.execute(stmt)
        approvals = result.scalars().all()

        for a in approvals:
            a.status = ApprovalStatus.EXPIRED
        await self.session.flush()
        return len(approvals)

    async def _get(self, approval_id: str) -> ApprovalModel | None:
        result = await self.session.execute(
            select(ApprovalModel).where(ApprovalModel.id == approval_id)
        )
        return result.scalar_one_or_none()
