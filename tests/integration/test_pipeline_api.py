"""Integration tests for pipeline definition and graph-run API."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from httpx import AsyncClient


def _minimal_pipeline(name: str = "Pipeline A") -> dict:
    return {
        "name": name,
        "description": "test pipeline",
        "nodes": [
            {
                "id": "start-1",
                "type": "start",
                "name": "Start",
                "position_x": 10,
                "position_y": 10,
                "config_json": {},
            },
            {
                "id": "agent-1",
                "type": "agent",
                "name": "Developer",
                "position_x": 200,
                "position_y": 10,
                "config_json": {"agent_name": "developer"},
            },
            {
                "id": "end-1",
                "type": "end",
                "name": "End",
                "position_x": 380,
                "position_y": 10,
                "config_json": {},
            },
        ],
        "edges": [
            {
                "id": "edge-1",
                "source_node_id": "start-1",
                "target_node_id": "agent-1",
                "transition_type": "on_success",
                "priority": 0,
            },
            {
                "id": "edge-2",
                "source_node_id": "agent-1",
                "target_node_id": "end-1",
                "transition_type": "on_success",
                "priority": 0,
            },
            {
                "id": "edge-3",
                "source_node_id": "agent-1",
                "target_node_id": "end-1",
                "transition_type": "on_failure",
                "priority": 1,
            },
        ],
    }


@pytest.mark.asyncio
class TestPipelineCRUD:

    async def test_create_get_validate_pipeline(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/pipelines", json=_minimal_pipeline())
        assert create_resp.status_code == 201
        created = create_resp.json()
        pipeline_id = created["id"]

        get_resp = await api_client.get(f"/api/v1/pipelines/{pipeline_id}")
        assert get_resp.status_code == 200
        fetched = get_resp.json()
        assert fetched["name"] == "Pipeline A"
        assert fetched["validation"]["valid"] is True

        validate_resp = await api_client.post(f"/api/v1/pipelines/{pipeline_id}/validate")
        assert validate_resp.status_code == 200
        assert validate_resp.json()["valid"] is True

    async def test_update_and_duplicate_pipeline(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/pipelines", json=_minimal_pipeline("Pipeline B"))
        pipeline_id = create_resp.json()["id"]

        patch_resp = await api_client.patch(
            f"/api/v1/pipelines/{pipeline_id}",
            json={"name": "Pipeline B Updated"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["name"] == "Pipeline B Updated"
        assert patch_resp.json()["version"] == 1

        duplicate_resp = await api_client.post(f"/api/v1/pipelines/{pipeline_id}/duplicate")
        assert duplicate_resp.status_code == 201
        assert duplicate_resp.json()["id"] != pipeline_id
        assert "(Copy)" in duplicate_resp.json()["name"]


@pytest.mark.asyncio
class TestPipelineTemplates:

    async def test_create_list_and_use_template(self, api_client: AsyncClient) -> None:
        payload = _minimal_pipeline("Template Pipeline")
        payload["is_template"] = True

        create_resp = await api_client.post("/api/v1/pipeline-templates", json=payload)
        assert create_resp.status_code == 201
        template_id = create_resp.json()["id"]
        assert create_resp.json()["is_template"] is True

        list_resp = await api_client.get("/api/v1/pipeline-templates")
        assert list_resp.status_code == 200
        assert any(item["id"] == template_id for item in list_resp.json())

        use_resp = await api_client.post(f"/api/v1/pipeline-templates/{template_id}/use")
        assert use_resp.status_code == 201
        used = use_resp.json()
        assert used["is_template"] is False
        assert used["id"] != template_id


@pytest.mark.asyncio
class TestPipelineRuns:

    async def test_run_pipeline_and_read_pipeline_run_endpoints(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/pipelines", json=_minimal_pipeline("Pipeline Run"))
        pipeline_id = create_resp.json()["id"]

        run_resp = await api_client.post(
            f"/api/v1/pipelines/{pipeline_id}/run",
            json={"user_task": "Build feature"},
        )
        assert run_resp.status_code == 201
        run = run_resp.json()
        assert run["status"] == "ready"

        run_id = run["id"]
        get_run_resp = await api_client.get(f"/api/v1/pipeline-runs/{run_id}")
        assert get_run_resp.status_code == 200

        nodes_resp = await api_client.get(f"/api/v1/pipeline-runs/{run_id}/nodes")
        assert nodes_resp.status_code == 200
        assert isinstance(nodes_resp.json(), list)

        transitions_resp = await api_client.get(f"/api/v1/pipeline-runs/{run_id}/transitions")
        assert transitions_resp.status_code == 200
        assert isinstance(transitions_resp.json(), list)

    async def test_run_pipeline_accepts_input_files_without_task_text(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/pipelines", json=_minimal_pipeline("Pipeline Folder Review"))
        pipeline_id = create_resp.json()["id"]

        run_resp = await api_client.post(
            f"/api/v1/pipelines/{pipeline_id}/run",
            json={
                "user_task": "",
                "input_files": [
                    {
                        "name": "auth.ts",
                        "relative_path": "src/auth/auth.ts",
                        "content": "export const auth = true;",
                        "mime_type": "text/typescript",
                    }
                ],
            },
        )
        assert run_resp.status_code == 201
        assert run_resp.json()["status"] == "ready"
        assert run_resp.json()["display_title"] == "Файл: src/auth/auth.ts"

    async def test_pipeline_run_404(self, api_client: AsyncClient) -> None:
        resp = await api_client.get(f"/api/v1/pipeline-runs/{uuid.uuid4()}")
        assert resp.status_code == 404
