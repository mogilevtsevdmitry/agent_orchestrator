"""Integration tests for health and metrics endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import ApprovalModel, EventModel, RunModel


def _override_db(db_session):
    from apps.api.dependencies import get_db
    from apps.api.main import app

    async def override():
        yield db_session

    app.dependency_overrides[get_db] = override


@pytest.mark.asyncio
class TestHealthEndpoints:
    async def test_health_details_returns_checks(self, api_client: AsyncClient):
        resp = await api_client.get("/health/details")
        assert resp.status_code == 200
        data = resp.json()
        assert "status" in data
        assert "checks" in data
        assert "database" in data["checks"]
        assert "redis" in data["checks"]

    async def test_health_metrics_aggregates(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id = str(uuid.uuid4())
        db_session.add(RunModel(id=run_id, user_task="Task A", status="running"))
        db_session.add(RunModel(id=str(uuid.uuid4()), user_task="Task B", status="completed"))
        db_session.add(
            ApprovalModel(
                id=str(uuid.uuid4()),
                run_id=run_id,
                step_id=str(uuid.uuid4()),
                status="pending",
            )
        )
        db_session.add(
            EventModel(
                id=str(uuid.uuid4()),
                event_type="step_started",
                run_id=run_id,
                timestamp=datetime.now(UTC),
            )
        )
        await db_session.commit()

        _override_db(db_session)
        resp = await api_client.get("/health/metrics")
        assert resp.status_code == 200
        data = resp.json()
        assert data["runs_total"] == 2
        assert data["pending_approvals"] == 1
        assert data["events_last_hour"] >= 1
        assert data["runs_by_status"]["running"] == 1
        assert data["runs_by_status"]["completed"] == 1
