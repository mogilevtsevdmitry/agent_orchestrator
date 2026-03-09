"""Integration tests for Stage 2 — Operational Maturity API extensions."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import (
    ArtifactModel,
    ApprovalModel,
    LogEventModel,
    RunModel,
    StepModel,
)


async def _seed_run(db: AsyncSession, status: str = "running") -> tuple[str, str]:
    run_id = str(uuid.uuid4())
    step_id = str(uuid.uuid4())
    db.add(RunModel(id=run_id, user_task="Test task", status=status))
    db.add(StepModel(
        id=step_id, run_id=run_id, agent_name="test-agent",
        instruction="do it", order=0, status="pending",
    ))
    await db.commit()
    return run_id, step_id


def _override_db(db_session):
    from apps.api.dependencies import get_db
    from apps.api.main import app

    async def override():
        yield db_session

    app.dependency_overrides[get_db] = override


# ── Retry endpoint ────────────────────────────────────


@pytest.mark.asyncio
class TestRetryRun:

    async def test_retry_failed_run(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session, status="failed")
        # Also fail the step
        step = (await db_session.get(StepModel, step_id))
        step.status = "failed"
        step.error = "Timeout"
        await db_session.commit()

        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/retry")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "created"
        assert data["retry_count"] == 1

    async def test_retry_non_failed(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, _ = await _seed_run(db_session, status="running")
        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/retry")
        assert resp.status_code == 400

    async def test_retry_404(self, api_client: AsyncClient):
        resp = await api_client.post(f"/api/v1/runs/{uuid.uuid4()}/retry")
        assert resp.status_code == 404


# ── Replan endpoint ───────────────────────────────────


@pytest.mark.asyncio
class TestReplanRun:

    async def test_replan_completed_run(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session, status="completed")
        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/replan")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "created"

        # Verify steps were removed
        steps_resp = await api_client.get(f"/api/v1/runs/{run_id}/steps")
        assert steps_resp.status_code == 200
        assert len(steps_resp.json()) == 0

    async def test_replan_running(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, _ = await _seed_run(db_session, status="running")
        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/replan")
        assert resp.status_code == 400


# ── Enhanced artifact model ───────────────────────────


@pytest.mark.asyncio
class TestEnhancedArtifacts:

    async def test_artifact_with_agent_and_metadata(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        agent_id = str(uuid.uuid4())
        db_session.add(ArtifactModel(
            id=str(uuid.uuid4()),
            step_id=step_id,
            run_id=run_id,
            path="/tmp/report.md",
            mime_type="text/markdown",
            size_bytes=2048,
            agent_id=agent_id,
            metadata_json={"format": "markdown", "pages": 5},
        ))
        await db_session.commit()

        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/runs/{run_id}/artifacts")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["path"] == "/tmp/report.md"


# ── Enhanced approvals ────────────────────────────────


@pytest.mark.asyncio
class TestEnhancedApprovals:

    async def test_approval_with_type_and_payload(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        db_session.add(ApprovalModel(
            id=str(uuid.uuid4()),
            step_id=step_id,
            run_id=run_id,
            approval_type="file_write",
            request_payload={"path": "/etc/config.yml", "action": "write"},
            agent_id=str(uuid.uuid4()),
        ))
        await db_session.commit()

        _override_db(db_session)

        resp = await api_client.get("/api/v1/approvals")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1


# ── Logs with step_id filter ─────────────────────────


@pytest.mark.asyncio
class TestLogsFiltering:

    async def test_filter_by_step_id(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        other_step_id = str(uuid.uuid4())

        db_session.add(LogEventModel(
            id=str(uuid.uuid4()), run_id=run_id,
            step_id=step_id, level="info", message="Step log",
        ))
        db_session.add(LogEventModel(
            id=str(uuid.uuid4()), run_id=run_id,
            step_id=other_step_id, level="info", message="Other step log",
        ))
        await db_session.commit()

        _override_db(db_session)

        resp = await api_client.get(f"/api/v1/runs/{run_id}/logs?step_id={step_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["message"] == "Step log"
