"""Integration tests for Permission Profile API endpoints."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


class TestCreateProfile:
    @pytest.mark.asyncio
    async def test_create_profile(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/permission-profiles", json={
            "name": "Read Only Agent",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Read Only Agent"
        assert data["slug"] == "read-only-agent"
        assert data["file_read_scope"] == "workspace_only"
        assert data["file_write_scope"] == "none"
        assert data["network_access_mode"] == "denied"
        assert data["shell_access"] is False
        assert data["enabled"] is True
        assert data["id"]

    @pytest.mark.asyncio
    async def test_create_full_access(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/permission-profiles", json={
            "name": "Full Access",
            "file_read_scope": "allowed_dirs",
            "file_write_scope": "allowed_dirs",
            "allowed_directories_json": ["/data"],
            "network_access_mode": "whitelist_only",
            "allowed_domains_json": ["api.openai.com"],
            "shell_access": True,
            "tool_access_mode": "whitelist_only",
            "allowed_tools_json": ["python"],
            "requires_approval_for_write": True,
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["file_read_scope"] == "allowed_dirs"
        assert data["allowed_directories_json"] == ["/data"]
        assert data["shell_access"] is True

    @pytest.mark.asyncio
    async def test_create_duplicate(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/permission-profiles", json={"name": "Dup"})
        resp = await api_client.post("/api/v1/permission-profiles", json={"name": "Dup"})
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_create_validation(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/permission-profiles", json={"name": ""})
        assert resp.status_code == 422


class TestListProfiles:
    @pytest.mark.asyncio
    async def test_list_empty(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/permission-profiles")
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_list_profiles(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/permission-profiles", json={"name": "P1"})
        await api_client.post("/api/v1/permission-profiles", json={"name": "P2"})
        resp = await api_client.get("/api/v1/permission-profiles")
        assert len(resp.json()) == 2

    @pytest.mark.asyncio
    async def test_list_enabled_only(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/permission-profiles", json={"name": "Active", "enabled": True})
        await api_client.post("/api/v1/permission-profiles", json={"name": "Inactive", "enabled": False})
        resp = await api_client.get("/api/v1/permission-profiles", params={"enabled_only": True})
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Active"


class TestGetProfile:
    @pytest.mark.asyncio
    async def test_get_profile(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/permission-profiles", json={"name": "Find Me"})
        pid = create_resp.json()["id"]
        resp = await api_client.get(f"/api/v1/permission-profiles/{pid}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "Find Me"

    @pytest.mark.asyncio
    async def test_get_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/permission-profiles/nonexistent")
        assert resp.status_code == 404


class TestUpdateProfile:
    @pytest.mark.asyncio
    async def test_update_profile(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/permission-profiles", json={"name": "Original"})
        pid = create_resp.json()["id"]
        resp = await api_client.patch(f"/api/v1/permission-profiles/{pid}", json={
            "name": "Updated",
            "file_read_scope": "allowed_dirs",
            "shell_access": True,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Updated"
        assert data["file_read_scope"] == "allowed_dirs"
        assert data["shell_access"] is True

    @pytest.mark.asyncio
    async def test_update_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.patch("/api/v1/permission-profiles/nope", json={"name": "X"})
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_update_empty(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/permission-profiles", json={"name": "E"})
        pid = create_resp.json()["id"]
        resp = await api_client.patch(f"/api/v1/permission-profiles/{pid}", json={})
        assert resp.status_code == 400


class TestEnableDisableProfile:
    @pytest.mark.asyncio
    async def test_enable(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/permission-profiles", json={"name": "P", "enabled": False})
        pid = create_resp.json()["id"]
        resp = await api_client.post(f"/api/v1/permission-profiles/{pid}/enable")
        assert resp.status_code == 200
        assert resp.json()["enabled"] is True

    @pytest.mark.asyncio
    async def test_disable(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/permission-profiles", json={"name": "P"})
        pid = create_resp.json()["id"]
        resp = await api_client.post(f"/api/v1/permission-profiles/{pid}/disable")
        assert resp.status_code == 200
        assert resp.json()["enabled"] is False

    @pytest.mark.asyncio
    async def test_enable_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/permission-profiles/nonexistent/enable")
        assert resp.status_code == 404
