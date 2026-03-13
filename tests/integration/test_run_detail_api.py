"""Integration tests for extended Run Detail API (Phase 5)."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import (
    ArtifactModel,
    LogEventModel,
    RunModel,
    StepModel,
)


async def _seed_run(db: AsyncSession) -> tuple[str, str]:
    """Create a run + step and return (run_id, step_id)."""
    run_id = str(uuid.uuid4())
    step_id = str(uuid.uuid4())
    db.add(RunModel(id=run_id, user_task="Test task", status="running"))
    db.add(
        StepModel(
            id=step_id,
            run_id=run_id,
            agent_name="test-agent",
            instruction="do it",
            order=0,
            status="running",
            title="Step Title",
            duration_ms=150,
            output_summary="all good",
        )
    )
    await db.commit()
    return run_id, step_id


# ── Run response extended fields ──────────────────────


@pytest.mark.asyncio
class TestRunResponseExtended:

    async def test_run_has_extended_fields(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, _step_id = await _seed_run(db_session)

        # patch api_client's db to use same session
        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}")
        assert resp.status_code == 200
        data = resp.json()
        run = data["run"]
        assert run["id"] == run_id
        assert "blocked_reason" in run
        assert "current_step_order" in run
        assert "retry_count" in run
        assert "parent_run_id" in run
        assert run["parent_run_id"] is None
        assert run["root_run_id"] == run_id
        assert "started_at" in run
        assert "finished_at" in run

    async def test_step_has_extended_fields(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}")
        assert resp.status_code == 200
        steps = resp.json()["steps"]
        assert len(steps) >= 1
        s = steps[0]
        assert s["title"] == "Step Title"
        assert s["duration_ms"] == 150
        assert s["output_summary"] == "all good"
        assert "validation_status" in s
        assert "failure_reason" in s

    async def test_step_failure_reason_falls_back_to_error(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        step = await db_session.get(StepModel, step_id)
        assert step is not None
        step.status = "failed"
        step.error = "GitHub API error: insufficient scope"
        step.failure_reason = None
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}")
        assert resp.status_code == 200
        steps = resp.json()["steps"]
        assert steps[0]["failure_reason"] == "GitHub API error: insufficient scope"


# ── Steps endpoint ────────────────────────────────────


@pytest.mark.asyncio
class TestGetRunSteps:

    async def test_list_steps(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/steps")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert data[0]["id"] == step_id

    async def test_steps_404(self, api_client: AsyncClient):
        resp = await api_client.get(f"/api/v1/runs/{uuid.uuid4()}/steps")
        assert resp.status_code == 404


# ── Children endpoint ────────────────────────────────


@pytest.mark.asyncio
class TestGetRunChildren:

    async def test_list_children(self, api_client: AsyncClient, db_session: AsyncSession):
        parent_id, _ = await _seed_run(db_session)
        child_id = str(uuid.uuid4())
        db_session.add(
            RunModel(
                id=child_id,
                user_task="Child task",
                status="created",
                parent_run_id=parent_id,
                root_run_id=parent_id,
            )
        )
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{parent_id}/children")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["id"] == child_id
        assert data[0]["parent_run_id"] == parent_id
        assert data[0]["root_run_id"] == parent_id

    async def test_children_404(self, api_client: AsyncClient):
        resp = await api_client.get(f"/api/v1/runs/{uuid.uuid4()}/children")
        assert resp.status_code == 404


# ── Logs endpoint ─────────────────────────────────────


@pytest.mark.asyncio
class TestGetRunLogs:

    async def test_list_logs(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        db_session.add(LogEventModel(
            id=str(uuid.uuid4()),
            run_id=run_id,
            step_id=step_id,
            level="info",
            event_type="step_started",
            message="Starting step",
            payload_json={},
        ))
        db_session.add(LogEventModel(
            id=str(uuid.uuid4()),
            run_id=run_id,
            level="error",
            event_type="step_failed",
            message="Step failed: timeout",
            payload_json={"reason": "timeout"},
        ))
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/logs")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["level"] == "info"
        assert data[1]["level"] == "error"
        assert data[1]["message"] == "Step failed: timeout"

    async def test_filter_by_level(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, _step_id = await _seed_run(db_session)
        db_session.add(LogEventModel(
            id=str(uuid.uuid4()), run_id=run_id, level="info",
            message="Info message",
        ))
        db_session.add(LogEventModel(
            id=str(uuid.uuid4()), run_id=run_id, level="error",
            message="Error message",
        ))
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/logs?level=error")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["level"] == "error"

    async def test_logs_404(self, api_client: AsyncClient):
        resp = await api_client.get(f"/api/v1/runs/{uuid.uuid4()}/logs")
        assert resp.status_code == 404


# ── Artifacts endpoint ────────────────────────────────


@pytest.mark.asyncio
class TestGetRunArtifacts:

    async def test_list_artifacts(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        db_session.add(ArtifactModel(
            id=str(uuid.uuid4()),
            step_id=step_id,
            run_id=run_id,
            path="/tmp/output.json",
            mime_type="application/json",
            size_bytes=1024,
            tags=["output"],
        ))
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/artifacts")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["path"] == "/tmp/output.json"
        assert data[0]["mime_type"] == "application/json"
        assert data[0]["size_bytes"] == 1024

    async def test_empty_artifacts(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, _ = await _seed_run(db_session)

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/artifacts")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_artifacts_404(self, api_client: AsyncClient):
        resp = await api_client.get(f"/api/v1/runs/{uuid.uuid4()}/artifacts")
        assert resp.status_code == 404


@pytest.mark.asyncio
class TestArtifactContent:

    async def test_get_artifact_content_from_step_output(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        artifact_id = str(uuid.uuid4())

        step = await db_session.get(StepModel, step_id)
        assert step is not None
        step.output_data = {"content": "# Done\n\nResult body"}
        db_session.add(ArtifactModel(
            id=artifact_id,
            step_id=step_id,
            run_id=run_id,
            path=f"runs/{run_id}/steps/{step_id}/output.md",
            mime_type="text/markdown",
            size_bytes=18,
        ))
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/artifacts/{artifact_id}/content")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == artifact_id
        assert data["mime_type"] == "text/markdown"
        assert data["content"] == "# Done\n\nResult body"
        assert data["truncated"] is False

    async def test_get_artifact_content_404_when_missing(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, _step_id = await _seed_run(db_session)

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/artifacts/{uuid.uuid4()}/content")
        assert resp.status_code == 404

    async def test_download_artifact_content(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        artifact_id = str(uuid.uuid4())

        step = await db_session.get(StepModel, step_id)
        assert step is not None
        step.output_data = {"content": "final text"}
        db_session.add(ArtifactModel(
            id=artifact_id,
            step_id=step_id,
            run_id=run_id,
            path=f"runs/{run_id}/steps/{step_id}/output.md",
            mime_type="text/markdown",
            size_bytes=10,
        ))
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/artifacts/{artifact_id}/download")
        assert resp.status_code == 200
        assert resp.text == "final text"
        assert "attachment; filename=\"output.md\"" in resp.headers["content-disposition"]

    async def test_download_artifact_prefers_file_content_over_step_output(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ):
        run_id, step_id = await _seed_run(db_session)
        artifact_id = str(uuid.uuid4())

        step = await db_session.get(StepModel, step_id)
        assert step is not None
        step.output_data = {
            "content": '{"version":"agent_result_v1","summary":"json fallback"}',
            "summary": "json fallback",
        }

        relative_path = f"runs/{run_id}/steps/{step_id}/review-report.md"
        target = tmp_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# Full Review Report\n\n## Summary\nReadable markdown.", encoding="utf-8")

        db_session.add(ArtifactModel(
            id=artifact_id,
            step_id=step_id,
            run_id=run_id,
            path=relative_path,
            mime_type="text/markdown",
            size_bytes=target.stat().st_size,
            tags=["generated", "report"],
        ))
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app
        import apps.api.routers.runs as runs_router

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override
        monkeypatch.setattr(runs_router, "get_settings", lambda: type("S", (), {"artifacts_dir": tmp_path})())

        resp = await api_client.get(f"/api/v1/runs/{run_id}/artifacts/{artifact_id}/download")
        assert resp.status_code == 200
        assert resp.text == "# Full Review Report\n\n## Summary\nReadable markdown."
        assert "attachment; filename=\"review-report.md\"" in resp.headers["content-disposition"]

    async def test_get_artifact_content_from_structured_output(self, api_client: AsyncClient, db_session: AsyncSession):
        run_id, step_id = await _seed_run(db_session)
        artifact_id = str(uuid.uuid4())

        step = await db_session.get(StepModel, step_id)
        assert step is not None
        step.output_data = {"tests_passed": False, "comment": "missing permissions"}
        db_session.add(ArtifactModel(
            id=artifact_id,
            step_id=step_id,
            run_id=run_id,
            path=f"runs/{run_id}/steps/{step_id}/output.md",
            mime_type="application/json",
            size_bytes=10,
        ))
        await db_session.commit()

        from apps.api.dependencies import get_db
        from apps.api.main import app

        async def override():
            yield db_session

        app.dependency_overrides[get_db] = override

        resp = await api_client.get(f"/api/v1/runs/{run_id}/artifacts/{artifact_id}/content")
        assert resp.status_code == 200
        content = resp.json()["content"]
        assert "\"tests_passed\": false" in content
        assert "\"comment\": \"missing permissions\"" in content
