"""Integration tests for Stage 2 — Operational Maturity API extensions."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import select

from apps.api.main import app
from libs.domain.config import Settings
from libs.domain.db.models import (
    ApprovalModel,
    ArtifactModel,
    LogEventModel,
    RunModel,
    StepModel,
    WorkspaceModel,
)
from libs.registry.service import AgentRegistryService

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession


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


async def _seed_agent(db: AsyncSession, name: str = "runtime-agent") -> str:
    svc = AgentRegistryService(db)
    agent = await svc.create(
        name=name,
        model_name="gpt-4o-mini",
        temperature=0.3,
        max_tokens=4096,
        enabled=True,
    )
    return agent.name


async def _seed_pre_analysis_stack(db: AsyncSession, execution_agent: str = "Frontend Developer") -> None:
    await _seed_agent(db, "Business Architect")
    await _seed_agent(db, "Tech Lead")
    await _seed_agent(db, execution_agent)


async def _seed_workspace(db: AsyncSession, root: Path, workspace_id: str = "ws-1") -> str:
    db.add(
        WorkspaceModel(
            id=workspace_id,
            name="Workspace",
            slug="workspace",
            root_directory=str(root),
            agents_directory=str(root / "agents"),
            documents_directory=str(root / "docs"),
            artifacts_directory=str(root / "artifacts"),
            logs_directory=str(root / "logs"),
        )
    )
    await db.commit()
    return workspace_id


def _override_db(db_session):
    from apps.api.dependencies import get_db
    from apps.api.main import app

    async def override():
        yield db_session

    app.dependency_overrides[get_db] = override


def _override_config_with_examples():
    from apps.api.dependencies import get_config
    from apps.api.main import app

    examples_dir = Path(__file__).resolve().parents[2] / "docs" / "examples"
    app.dependency_overrides[get_config] = lambda: SimpleNamespace(
        agents_dir=examples_dir,
        database_url="sqlite+aiosqlite://",
        redis_url="redis://localhost:6379/0",
        default_model="gpt-4o-mini",
        litellm_api_base="",
        litellm_api_key="",
    )


# ── Create run orchestration ─────────────────────────


@pytest.mark.asyncio
class TestCreateRunOrchestration:

    async def test_create_run_queues_execution(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_pre_analysis_stack(db_session)

        resp = await api_client.post("/api/v1/runs", json={"user_task": "Implement feature"})
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "ready"

        steps = (
            await db_session.execute(select(StepModel).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert [step.agent_name for step in steps] == [
            "Business Architect",
            "Tech Lead",
            "Frontend Developer",
        ]

    async def test_create_run_idempotency_key(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_pre_analysis_stack(db_session)

        payload = {"user_task": "Build report", "idempotency_key": "run-create-123"}
        first = await api_client.post("/api/v1/runs", json=payload)
        second = await api_client.post("/api/v1/runs", json=payload)

        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json()["id"] == second.json()["id"]

    async def test_create_run_with_explicit_governance_agent_stops_at_that_step(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_pre_analysis_stack(db_session)

        resp = await api_client.post(
            "/api/v1/runs",
            json={"user_task": "Analyze task", "agent": "Tech Lead"},
        )

        assert resp.status_code == 201
        steps = (
            await db_session.execute(select(StepModel).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert [step.agent_name for step in steps] == ["Business Architect", "Tech Lead"]

    async def test_create_run_accepts_input_files_and_local_project_source(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        tmp_path: Path,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_pre_analysis_stack(db_session)
        workspace_root = tmp_path / "workspace"
        project_dir = workspace_root / "projects" / "demo"
        project_dir.mkdir(parents=True, exist_ok=True)
        workspace_id = await _seed_workspace(db_session, workspace_root)

        resp = await api_client.post(
            "/api/v1/runs",
            json={
                "user_task": "",
                "workspace_id": workspace_id,
                "input_files": [
                    {
                        "name": "task.md",
                        "content": "Сделай README для проекта",
                        "mime_type": "text/markdown",
                    }
                ],
                "project_source": {
                    "type": "local_path",
                    "local_path": "projects/demo",
                },
            },
        )

        assert resp.status_code == 201
        run = await db_session.get(RunModel, resp.json()["id"])
        assert run is not None
        assert run.workspace_id == workspace_id
        assert "Сделай README" in run.user_task
        assert run.config["project_context"]["working_directory"] == "projects/demo"
        assert run.config["input_files"][0]["name"] == "task.md"

        steps = (
            await db_session.execute(select(StepModel).where(StepModel.run_id == run.id).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert steps[0].input_data["project_context"]["working_directory"] == "projects/demo"


# ── Tenant isolation for runs ────────────────────────


@pytest.mark.asyncio
class TestRunTenantIsolation:

    async def test_list_runs_filtered_by_tenant(self, api_client: AsyncClient, db_session: AsyncSession):
        db_session.add(RunModel(id=str(uuid.uuid4()), user_task="Tenant A", status="created", workspace_id="tenant-a"))
        db_session.add(RunModel(id=str(uuid.uuid4()), user_task="Tenant B", status="created", workspace_id="tenant-b"))
        await db_session.commit()

        _override_db(db_session)
        original_settings = app.state.settings
        app.state.settings = Settings(auth_enabled=True, api_keys="user-key", default_tenant_id="tenant-a")

        try:
            resp = await api_client.get(
                "/api/v1/runs",
                headers={
                    "x-api-key": "user-key",
                    "x-tenant-id": "tenant-a",
                    "x-user-roles": "viewer",
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert len(data) == 1
            assert data[0]["workspace_id"] == "tenant-a"
        finally:
            app.state.settings = original_settings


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
        assert data["status"] == "ready"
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
        run_id, _step_id = await _seed_run(db_session, status="completed")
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


# ── Resume endpoint ───────────────────────────────────


@pytest.mark.asyncio
class TestResumeRun:

    async def test_resume_paused_queues(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, _ = await _seed_run(db_session, status="paused")
        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/resume")
        assert resp.status_code == 200
        assert resp.json()["status"] == "queued"

        run = await db_session.get(RunModel, run_id)
        assert run is not None
        assert run.status == "ready"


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
