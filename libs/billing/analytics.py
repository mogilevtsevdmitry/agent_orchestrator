"""Cost analytics and budget controls."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import LedgerEventModel


class CostAnalytics:
    """Aggregates cost data from the ledger."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_run_cost(self, run_id: str) -> dict[str, Any]:
        """Get total cost for a run."""
        result = await self.session.execute(
            select(
                func.sum(LedgerEventModel.tokens_in).label("total_tokens_in"),
                func.sum(LedgerEventModel.tokens_out).label("total_tokens_out"),
                func.sum(LedgerEventModel.cost).label("total_cost"),
                func.count().label("invocations"),
            ).where(LedgerEventModel.run_id == run_id)
        )
        row = result.one()
        return {
            "run_id": run_id,
            "total_tokens_in": row.total_tokens_in or 0,
            "total_tokens_out": row.total_tokens_out or 0,
            "total_cost": float(row.total_cost or 0),
            "invocations": row.invocations,
        }

    async def get_cost_by_model(self, run_id: str | None = None) -> list[dict[str, Any]]:
        """Get cost breakdown by model."""
        stmt = select(
            LedgerEventModel.model,
            func.sum(LedgerEventModel.tokens_in).label("tokens_in"),
            func.sum(LedgerEventModel.tokens_out).label("tokens_out"),
            func.sum(LedgerEventModel.cost).label("cost"),
            func.count().label("invocations"),
        ).group_by(LedgerEventModel.model)

        if run_id:
            stmt = stmt.where(LedgerEventModel.run_id == run_id)

        result = await self.session.execute(stmt)
        return [
            {
                "model": row.model,
                "tokens_in": row.tokens_in or 0,
                "tokens_out": row.tokens_out or 0,
                "cost": float(row.cost or 0),
                "invocations": row.invocations,
            }
            for row in result
        ]
