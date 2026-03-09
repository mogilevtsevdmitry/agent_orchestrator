"""Integration tests for Workspace API endpoints."""

from __future__ import annotations

import os
import tempfile

import pytest
from httpx import AsyncClient

# api_client fixture is provided by tests/conftest.py


@pytest.fixture
def tmp_dirs():
    """Temporary directory structure for workspace testing."""
    with tempfile.TemporaryDirectory() as root:
        agents_dir = os.path.join(root, "agents")
        docs_dir = os.path.join(root, "docs")
        artifacts_dir = os.path.join(root, "artifacts")
        os.makedirs(agents_dir)
        os.makedirs(docs_dir)
        os.makedirs(artifacts_dir)
        yield {
            "root": root,
            "agents": agents_dir,
            "docs": docs_dir,
            "artifacts": artifacts_dir,
        }


# ── POST /workspaces ─────────────────────────────────


class TestCreateWorkspace:
    @pytest.mark.asyncio
    async def test_create_workspace(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        resp = await api_client.post("/api/v1/workspaces", json={
            "name": "My Workspace",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
            "description": "Test workspace",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "My Workspace"
        assert data["slug"] == "my-workspace"
        assert data["description"] == "Test workspace"
        assert data["status"] == "active"
        assert data["is_default"] is False
        assert data["id"]

    @pytest.mark.asyncio
    async def test_create_default_workspace(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        resp = await api_client.post("/api/v1/workspaces", json={
            "name": "Default WS",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
            "is_default": True,
        })
        assert resp.status_code == 201
        assert resp.json()["is_default"] is True

    @pytest.mark.asyncio
    async def test_create_workspace_validation(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/workspaces", json={
            "name": "",
            "root_directory": "/some/path",
            "agents_directory": "/some/path/agents",
        })
        assert resp.status_code == 422  # Pydantic validation

    @pytest.mark.asyncio
    async def test_create_duplicate_name(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        await api_client.post("/api/v1/workspaces", json={
            "name": "Duplicate",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        resp2 = await api_client.post("/api/v1/workspaces", json={
            "name": "Duplicate",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        assert resp2.status_code == 409


# ── GET /workspaces ───────────────────────────────────


class TestListWorkspaces:
    @pytest.mark.asyncio
    async def test_list_empty(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/workspaces")
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_list_workspaces(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        await api_client.post("/api/v1/workspaces", json={
            "name": "WS 1",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        await api_client.post("/api/v1/workspaces", json={
            "name": "WS 2",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        resp = await api_client.get("/api/v1/workspaces")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2


# ── GET /workspaces/:id ──────────────────────────────


class TestGetWorkspace:
    @pytest.mark.asyncio
    async def test_get_workspace(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        create_resp = await api_client.post("/api/v1/workspaces", json={
            "name": "Find Me",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        ws_id = create_resp.json()["id"]

        resp = await api_client.get(f"/api/v1/workspaces/{ws_id}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "Find Me"

    @pytest.mark.asyncio
    async def test_get_workspace_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/workspaces/nonexistent-id")
        assert resp.status_code == 404


# ── PATCH /workspaces/:id ─────────────────────────────


class TestUpdateWorkspace:
    @pytest.mark.asyncio
    async def test_update_workspace(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        create_resp = await api_client.post("/api/v1/workspaces", json={
            "name": "Original",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        ws_id = create_resp.json()["id"]

        resp = await api_client.patch(f"/api/v1/workspaces/{ws_id}", json={
            "name": "Updated",
            "description": "New description",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Updated"
        assert data["slug"] == "updated"
        assert data["description"] == "New description"

    @pytest.mark.asyncio
    async def test_update_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.patch("/api/v1/workspaces/nonexistent", json={"name": "X"})
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_update_empty_body(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        create_resp = await api_client.post("/api/v1/workspaces", json={
            "name": "No Update",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        ws_id = create_resp.json()["id"]
        resp = await api_client.patch(f"/api/v1/workspaces/{ws_id}", json={})
        assert resp.status_code == 400


# ── POST /workspaces/:id/set-default ──────────────────


class TestSetDefaultWorkspace:
    @pytest.mark.asyncio
    async def test_set_default(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        r1 = await api_client.post("/api/v1/workspaces", json={
            "name": "WS 1",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
            "is_default": True,
        })
        r2 = await api_client.post("/api/v1/workspaces", json={
            "name": "WS 2",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        ws1_id = r1.json()["id"]
        ws2_id = r2.json()["id"]

        # Set ws2 as default
        resp = await api_client.post(f"/api/v1/workspaces/{ws2_id}/set-default")
        assert resp.status_code == 200
        assert resp.json()["is_default"] is True

        # Check ws1 is no longer default
        check = await api_client.get(f"/api/v1/workspaces/{ws1_id}")
        assert check.json()["is_default"] is False

    @pytest.mark.asyncio
    async def test_set_default_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/workspaces/nonexistent/set-default")
        assert resp.status_code == 404


# ── POST /workspaces/:id/validate ─────────────────────


class TestValidateWorkspace:
    @pytest.mark.asyncio
    async def test_validate_valid(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        create_resp = await api_client.post("/api/v1/workspaces", json={
            "name": "Valid WS",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        ws_id = create_resp.json()["id"]

        resp = await api_client.post(f"/api/v1/workspaces/{ws_id}/validate")
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert data["errors"] == []

    @pytest.mark.asyncio
    async def test_validate_invalid(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        create_resp = await api_client.post("/api/v1/workspaces", json={
            "name": "Invalid WS",
            "root_directory": "/nonexistent/path",
            "agents_directory": "/nonexistent/path/agents",
        })
        ws_id = create_resp.json()["id"]

        resp = await api_client.post(f"/api/v1/workspaces/{ws_id}/validate")
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False
        assert len(data["errors"]) > 0


# ── POST /workspaces/:id/scan ─────────────────────────


class TestScanWorkspace:
    @pytest.mark.asyncio
    async def test_scan_empty(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        create_resp = await api_client.post("/api/v1/workspaces", json={
            "name": "Empty Scan",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        ws_id = create_resp.json()["id"]

        resp = await api_client.post(f"/api/v1/workspaces/{ws_id}/scan")
        assert resp.status_code == 200
        assert resp.json()["agents_found"] == 0

    @pytest.mark.asyncio
    async def test_scan_with_agents(self, api_client: AsyncClient, tmp_dirs: dict) -> None:
        # Create agent directory with config
        agent_dir = os.path.join(tmp_dirs["agents"], "test_agent")
        os.makedirs(agent_dir)
        with open(os.path.join(agent_dir, "agent.yaml"), "w") as f:
            f.write("name: test_agent\n")

        create_resp = await api_client.post("/api/v1/workspaces", json={
            "name": "With Agents",
            "root_directory": tmp_dirs["root"],
            "agents_directory": tmp_dirs["agents"],
        })
        ws_id = create_resp.json()["id"]

        resp = await api_client.post(f"/api/v1/workspaces/{ws_id}/scan")
        assert resp.status_code == 200
        assert resp.json()["agents_found"] == 1

    @pytest.mark.asyncio
    async def test_scan_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/workspaces/nonexistent/scan")
        assert resp.status_code == 404
