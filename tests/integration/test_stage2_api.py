"""Integration tests for Stage 2 — Operational Maturity API extensions."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from apps.api.dependencies import get_run_dispatcher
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
from libs.providers.service import ProviderService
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
            name=f"Workspace {workspace_id}",
            slug=f"workspace-{workspace_id}",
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
        assert [step.agent_name for step in steps] == ["Business Architect", "Tech Lead"]
        assert data["display_title"] == "Implement feature"

    async def test_create_run_prefers_developer_over_review_agent(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_agent(db_session, "Business Architect")
        await _seed_agent(db_session, "Tech Lead")
        await _seed_agent(db_session, "Code Review")
        await _seed_agent(db_session, "QA")
        await _seed_agent(db_session, "Frontend Developer")

        resp = await api_client.post("/api/v1/runs", json={"user_task": "Implement audit logging"})

        assert resp.status_code == 201
        steps = (
            await db_session.execute(select(StepModel).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert [step.agent_name for step in steps] == ["Business Architect", "Tech Lead"]

    async def test_create_run_prefers_review_agent_for_review_only_task(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_agent(db_session, "Business Architect")
        await _seed_agent(db_session, "Tech Lead")
        await _seed_agent(db_session, "Code Review")
        await _seed_agent(db_session, "Frontend Developer")

        resp = await api_client.post(
            "/api/v1/runs",
            json={"user_task": "Проведи код-ревью уже реализованного модуля авторизации без изменений в коде."},
        )

        assert resp.status_code == 201
        run = await db_session.get(RunModel, resp.json()["id"])
        assert run is not None
        assert run.config["pre_analysis"]["selected_execution_agent"] == "Code Review"
        assert run.config["allow_validation_without_implementation"] is True

        steps = (
            await db_session.execute(select(StepModel).where(StepModel.run_id == run.id).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert [step.agent_name for step in steps] == ["Business Architect", "Tech Lead"]

    async def test_create_run_prefers_review_agent_when_user_forbids_fixes(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_agent(db_session, "Business Architect")
        await _seed_agent(db_session, "Tech Lead")
        await _seed_agent(db_session, "Code Review")
        await _seed_agent(db_session, "Frontend Developer")

        resp = await api_client.post(
            "/api/v1/runs",
            json={
                "user_task": (
                    "Проведи код-ревью вложенного файла. Пусть этим занимается один код-ревьюер. "
                    "Остальные агенты не нужны. Нужен только анализ файла и отчет, ничего исправлять не нужно."
                )
            },
        )

        assert resp.status_code == 201
        run = await db_session.get(RunModel, resp.json()["id"])
        assert run is not None
        assert run.config["pre_analysis"]["selected_execution_agent"] == "Code Review"
        assert run.config["task_intent"] == "review"
        assert run.config["allow_validation_without_implementation"] is True

    async def test_create_run_includes_available_execution_agents_in_governance_context(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_agent(db_session, "Business Architect")
        await _seed_agent(db_session, "Tech Lead")
        await _seed_agent(db_session, "Frontend Developer")
        await _seed_agent(db_session, "QA")
        await _seed_agent(db_session, "Code Review")
        await _seed_agent(db_session, "SQL Architect")
        await _seed_agent(db_session, "Senior Backend Architect")

        resp = await api_client.post("/api/v1/runs", json={"user_task": "Implement audit logging"})

        assert resp.status_code == 201
        run = await db_session.get(RunModel, resp.json()["id"])
        assert run is not None
        names = [item["name"] for item in run.config["available_execution_agents"]]
        keys = [item["key"] for item in run.config["available_execution_agents"]]
        assert names == ["Code Review", "Frontend Developer", "QA", "SQL Architect", "Senior Backend Architect"]
        assert keys == ["code-review", "frontend-developer", "qa", "sql-architect", "senior-backend-architect"]

        steps = (
            await db_session.execute(select(StepModel).where(StepModel.run_id == run.id).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert steps[0].input_data["available_execution_agents"][0]["name"] == "Code Review"
        assert steps[1].input_data["available_execution_agents"][1]["name"] == "Frontend Developer"
        assert "tech-lead" in [item["key"] for item in steps[0].input_data["available_agents"]]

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

    async def test_create_run_planned_mode_uses_planner_output(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_agent(db_session, "Frontend Developer")
        await _seed_agent(db_session, "QA")

        from apps.api.dependencies import get_llm_service

        llm = AsyncMock()
        llm.complete = AsyncMock(
            return_value=SimpleNamespace(
                content=(
                    '```json\n{"pipeline_name":"delivery-plan","steps":['
                    '{"agent_name":"Frontend Developer","title":"Implement UI","instruction":"Собери интерфейс запуска."},'
                    '{"agent_name":"QA","title":"Validate flow","instruction":"Проверь пользовательский сценарий."}'
                    "]}\n```"
                )
            )
        )
        app.dependency_overrides[get_llm_service] = lambda: llm

        try:
            resp = await api_client.post(
                "/api/v1/runs",
                json={"user_task": "Собери flow запуска и проверь его", "execution_mode": "planned"},
            )
        finally:
            app.dependency_overrides.pop(get_llm_service, None)

        assert resp.status_code == 201
        run = await db_session.get(RunModel, resp.json()["id"])
        assert run is not None
        assert run.config["planning"]["generated"] is True
        assert run.config["planning"]["pipeline_name"] == "delivery-plan"
        assert run.config["pre_analysis"]["enabled"] is False

        steps = (
            await db_session.execute(select(StepModel).where(StepModel.run_id == run.id).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert [step.agent_name for step in steps] == ["Frontend Developer", "QA"]
        assert steps[0].input_data["planned_execution"] is True
        assert steps[1].title == "Validate flow"

    async def test_create_child_run_inherits_root_and_workspace(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        tmp_path: Path,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_pre_analysis_stack(db_session)
        workspace_id = await _seed_workspace(db_session, tmp_path / "workspace")

        parent_resp = await api_client.post(
            "/api/v1/runs",
            json={"user_task": "Design parent delivery", "workspace_id": workspace_id},
        )
        assert parent_resp.status_code == 201
        parent_id = parent_resp.json()["id"]

        child_resp = await api_client.post(
            "/api/v1/runs",
            json={"user_task": "Implement child task", "parent_run_id": parent_id},
        )

        assert child_resp.status_code == 201
        child_data = child_resp.json()
        assert child_data["parent_run_id"] == parent_id
        assert child_data["root_run_id"] == parent_id
        assert child_data["workspace_id"] == workspace_id

    async def test_create_child_run_rejects_workspace_mismatch(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        tmp_path: Path,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_pre_analysis_stack(db_session)
        parent_workspace_id = await _seed_workspace(db_session, tmp_path / "workspace-a", workspace_id="ws-parent")
        child_workspace_id = await _seed_workspace(db_session, tmp_path / "workspace-b", workspace_id="ws-child")

        parent_resp = await api_client.post(
            "/api/v1/runs",
            json={"user_task": "Design parent delivery", "workspace_id": parent_workspace_id},
        )
        assert parent_resp.status_code == 201

        child_resp = await api_client.post(
            "/api/v1/runs",
            json={
                "user_task": "Implement child task",
                "parent_run_id": parent_resp.json()["id"],
                "workspace_id": child_workspace_id,
            },
        )

        assert child_resp.status_code == 400
        assert child_resp.json()["detail"] == "Child run workspace must match parent run workspace"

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

    async def test_create_run_direct_execution_skips_pre_analysis_for_explicit_agent(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_agent(db_session, "Code Review")

        resp = await api_client.post(
            "/api/v1/runs",
            json={
                "user_task": "Проведи код-ревью модуля авторизации и верни замечания.",
                "agent": "Code Review",
                "execution_mode": "direct",
            },
        )

        assert resp.status_code == 201
        run = await db_session.get(RunModel, resp.json()["id"])
        assert run is not None
        assert run.config["pre_analysis"]["enabled"] is False

        steps = (
            await db_session.execute(select(StepModel).where(StepModel.run_id == run.id).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert [step.agent_name for step in steps] == ["Code Review"]
        assert steps[0].input_data["phase"] == "execution"
        assert steps[0].input_data["direct_execution"] is True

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
        assert run.config["display_title"] == "Файл: task.md"
        assert run.config["project_context"]["working_directory"] == "projects/demo"
        assert run.config["input_files"][0]["name"] == "task.md"
        assert run.config["input_files"][0]["relative_path"] == "task.md"

        steps = (
            await db_session.execute(select(StepModel).where(StepModel.run_id == run.id).order_by(StepModel.order.asc()))
        ).scalars().all()
        assert steps[0].input_data["project_context"]["working_directory"] == "projects/demo"

    async def test_create_run_preserves_relative_paths_for_folder_uploads(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        _override_db(db_session)
        _override_config_with_examples()
        await _seed_agent(db_session, "Code Review")

        resp = await api_client.post(
            "/api/v1/runs",
            json={
                "user_task": "Проведи код-ревью папки.",
                "agent": "Code Review",
                "execution_mode": "direct",
                "input_files": [
                    {
                        "name": "auth.ts",
                        "relative_path": "src/modules/auth/auth.ts",
                        "content": "export const auth = true;",
                        "mime_type": "text/typescript",
                    },
                    {
                        "name": "index.ts",
                        "relative_path": "src/modules/auth/index.ts",
                        "content": "export * from './auth';",
                        "mime_type": "text/typescript",
                    },
                ],
            },
        )

        assert resp.status_code == 201
        run = await db_session.get(RunModel, resp.json()["id"])
        assert run is not None
        assert "src/modules/auth/auth.ts" in run.user_task
        assert run.config["input_files"][0]["relative_path"] == "src/modules/auth/auth.ts"
        assert run.config["input_files"][1]["relative_path"] == "src/modules/auth/index.ts"
        assert run.config["display_title"] == "Проведи код ревью папки"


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


@pytest.mark.asyncio
class TestRetryRunStep:

    async def test_retry_failed_step(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session, status="failed")
        step = await db_session.get(StepModel, step_id)
        assert step is not None
        step.status = "failed"
        step.error = "Shell command timed out after 30s"
        step.failure_reason = "Shell command timed out after 30s"
        step.output_summary = "timeout"
        step.started_at = step.completed_at = None
        next_step = StepModel(
            id=str(uuid.uuid4()),
            run_id=run_id,
            agent_name="QA",
            instruction="validate",
            order=1,
            status="pending",
        )
        db_session.add(next_step)
        await db_session.commit()

        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/steps/{step_id}/retry")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ready"
        assert data["retry_count"] == 1

        refreshed_step = await db_session.get(StepModel, step_id)
        assert refreshed_step is not None
        await db_session.refresh(refreshed_step)
        assert refreshed_step.status == "pending"
        assert refreshed_step.error is None
        assert refreshed_step.failure_reason is None
        assert refreshed_step.output_summary == ""
        assert refreshed_step.retry_count == 1

        refreshed_run = await db_session.get(RunModel, run_id)
        assert refreshed_run is not None
        await db_session.refresh(refreshed_run)
        assert refreshed_run.status == "ready"

    async def test_retry_failed_step_requires_failed_run(
        self, api_client: AsyncClient, db_session: AsyncSession
    ):
        run_id, step_id = await _seed_run(db_session, status="running")
        step = await db_session.get(StepModel, step_id)
        assert step is not None
        step.status = "failed"
        await db_session.commit()

        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/steps/{step_id}/retry")
        assert resp.status_code == 400

    async def test_retry_failed_step_requires_failed_step(
        self, api_client: AsyncClient, db_session: AsyncSession
    ):
        run_id, step_id = await _seed_run(db_session, status="failed")
        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/steps/{step_id}/retry")
        assert resp.status_code == 400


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

    async def test_resume_needs_clarification_queues(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, _ = await _seed_run(db_session, status="needs_clarification")
        _override_db(db_session)

        resp = await api_client.post(f"/api/v1/runs/{run_id}/resume")
        assert resp.status_code == 200
        assert resp.json()["status"] == "queued"

        run = await db_session.get(RunModel, run_id)
        assert run is not None
        assert run.status == "ready"

    async def test_resume_paused_persists_comment_for_next_step(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
    ):
        run_id, step_id = await _seed_run(db_session, status="paused")
        step = await db_session.get(StepModel, step_id)
        assert step is not None
        step.status = "completed"
        next_step = StepModel(
            id=str(uuid.uuid4()),
            run_id=run_id,
            agent_name="Tech Lead",
            instruction="Need clarification",
            order=1,
            status="pending",
            input_data={},
        )
        db_session.add(next_step)
        await db_session.commit()

        _override_db(db_session)

        resp = await api_client.post(
            f"/api/v1/runs/{run_id}/resume?comment=%D0%9D%D1%83%D0%B6%D0%BD%D0%BE%20%D0%BB%D0%BE%D0%B3%D0%B8%D1%80%D0%BE%D0%B2%D0%B0%D1%82%D1%8C%20%D1%82%D0%B0%D0%BA%D0%B6%D0%B5%20%D0%B2%D1%85%D0%BE%D0%B4%20%D1%87%D0%B5%D1%80%D0%B5%D0%B7%20refresh%20token",
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "queued"

        run = await db_session.get(RunModel, run_id)
        assert run is not None
        await db_session.refresh(run)
        assert run.status == "ready"
        assert run.config["clarifications"][0]["comment"] == "Нужно логировать также вход через refresh token"

        refreshed_next_step = await db_session.get(StepModel, next_step.id)
        assert refreshed_next_step is not None
        await db_session.refresh(refreshed_next_step)
        assert refreshed_next_step.input_data["user_clarifications"] == [
            "Нужно логировать также вход через refresh token"
        ]


@pytest.mark.asyncio
class TestImproveTask:

    async def test_improve_task_returns_llm_result(self, api_client: AsyncClient, db_session: AsyncSession):
        _override_db(db_session)
        _override_config_with_examples()
        provider_service = ProviderService(db_session)
        provider = await provider_service.create(
            name="OpenRouter",
            type="openrouter",
            api_key="provider-secret",
            enabled=True,
            is_default=True,
        )
        await provider_service.sync_models(
            provider.id,
            [
                {"model_name": "google/gemini-2.5-flash-lite", "display_name": "Gemini", "enabled": True, "is_default": True},
            ],
        )

        from apps.api.dependencies import get_llm_service

        llm = AsyncMock()
        llm.complete = AsyncMock(
            return_value=SimpleNamespace(
                content=(
                    "## Цель\n"
                    "- Провести код-ревью только вложенного файла.\n\n"
                    "## Что не делать\n"
                    "- Не вносить исправления."
                )
            )
        )
        app.dependency_overrides[get_llm_service] = lambda: llm

        try:
            resp = await api_client.post(
                "/api/v1/runs/improve-task",
                json={
                    "task": (
                        "Проведи код-ревью вложенного файла. Пусть этим занимается один код-ревьюер. "
                        "Нужен только анализ файла и отчет, ничего исправлять не нужно."
                    ),
                    "agent": "Code Review",
                    "input_file_names": ["benchmark-review-test.tsx"],
                },
            )
        finally:
            app.dependency_overrides.pop(get_llm_service, None)

        assert resp.status_code == 200
        assert "Провести код-ревью" in resp.json()["improved_task"]
        assert llm.complete.await_count == 1
        assert llm.complete.await_args.kwargs["model"] == "openrouter/google/gemini-2.5-flash-lite"
        assert llm.complete.await_args.kwargs["api_key"] == "provider-secret"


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

    async def test_approve_auto_resumes_policy_aware_run(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session, status="paused")
        approval_id = str(uuid.uuid4())
        run = await db_session.get(RunModel, run_id)
        assert run is not None
        run.blocked_reason = "Action 'system.file.write' requires approval"
        run.config = {
            "queue_policy": {
                "queue": "high",
                "bucket": "work-item:root-1",
                "concurrency_limit": 1,
                "auto_resume_on_approval": True,
            }
        }
        db_session.add(ApprovalModel(
            id=approval_id,
            step_id=step_id,
            run_id=run_id,
            approval_type="file_write",
            request_payload={"approval_key": "key-1"},
            status="pending",
        ))
        await db_session.commit()

        queued: list[str] = []
        app.dependency_overrides[get_run_dispatcher] = lambda: (lambda queued_run_id: queued.append(queued_run_id))
        _override_db(db_session)

        resp = await api_client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            json={"reviewer": "reviewer-1", "comment": "ok"},
        )
        assert resp.status_code == 200
        assert queued == [run_id]

        await db_session.refresh(run)
        assert run.status == "ready"
        assert run.blocked_reason is None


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
