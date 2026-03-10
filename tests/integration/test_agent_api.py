"""Integration tests for Agent CRUD API endpoints."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from httpx import AsyncClient


class TestCreateAgent:
    @pytest.mark.asyncio
    async def test_create_agent(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/agents", json={
            "name": "Code Writer",
            "description": "Writes code",
            "role": "developer",
            "capabilities": ["python", "javascript"],
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Code Writer"
        assert data["slug"] == "code-writer"
        assert data["role"] == "developer"
        assert data["capabilities"] == ["python", "javascript"]
        assert data["enabled"] is True
        assert data["temperature"] == 0.3
        assert data["max_tokens"] == 4096
        assert data["id"]

    @pytest.mark.asyncio
    async def test_create_with_provider(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/agents", json={
            "name": "GPT Agent",
            "provider_id": "some-provider-id",
            "model_name": "gpt-4o",
            "temperature": 0.7,
            "max_tokens": 8192,
            "system_prompt": "You are a helpful agent.",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["provider_id"] == "some-provider-id"
        assert data["model_name"] == "gpt-4o"
        assert data["temperature"] == 0.7
        assert data["max_tokens"] == 8192
        assert data["system_prompt"] == "You are a helpful agent."

    @pytest.mark.asyncio
    async def test_create_duplicate(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/agents", json={"name": "Dup"})
        resp = await api_client.post("/api/v1/agents", json={"name": "Dup"})
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_create_validation(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/agents", json={"name": ""})
        assert resp.status_code == 422


class TestListAgents:
    @pytest.mark.asyncio
    async def test_list_empty(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/agents")
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_list_agents(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/agents", json={"name": "A1"})
        await api_client.post("/api/v1/agents", json={"name": "A2"})
        resp = await api_client.get("/api/v1/agents")
        assert len(resp.json()) == 2

    @pytest.mark.asyncio
    async def test_list_enabled_only(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/agents", json={"name": "Enabled", "enabled": True})
        await api_client.post("/api/v1/agents", json={"name": "Disabled", "enabled": False})
        resp = await api_client.get("/api/v1/agents", params={"enabled_only": True})
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Enabled"


class TestGetAgent:
    @pytest.mark.asyncio
    async def test_get_agent(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/agents", json={"name": "Find Me"})
        aid = create_resp.json()["id"]
        resp = await api_client.get(f"/api/v1/agents/{aid}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "Find Me"

    @pytest.mark.asyncio
    async def test_get_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/agents/nonexistent")
        assert resp.status_code == 404


class TestUpdateAgent:
    @pytest.mark.asyncio
    async def test_update_agent(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/agents", json={"name": "Original"})
        aid = create_resp.json()["id"]
        resp = await api_client.patch(f"/api/v1/agents/{aid}", json={
            "name": "Updated",
            "description": "New description",
            "temperature": 0.9,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Updated"
        assert data["slug"] == "updated"
        assert data["description"] == "New description"
        assert data["temperature"] == 0.9

    @pytest.mark.asyncio
    async def test_update_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.patch("/api/v1/agents/nope", json={"name": "X"})
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_update_empty(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/agents", json={"name": "E"})
        aid = create_resp.json()["id"]
        resp = await api_client.patch(f"/api/v1/agents/{aid}", json={})
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_update_tool_grants_and_policies(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/agents", json={"name": "Perm Agent"})
        aid = create_resp.json()["id"]
        resp = await api_client.patch(
            f"/api/v1/agents/{aid}",
            json={
                "tool_grants": ["system.read", "github.pr.create"],
                "policies": {"requires_manual_review": True},
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tool_grants"] == ["system.read", "github.pr.create"]
        assert data["policies"]["requires_manual_review"] is True


class TestEnableDisableAgent:
    @pytest.mark.asyncio
    async def test_enable(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/agents", json={"name": "A", "enabled": False})
        aid = create_resp.json()["id"]
        resp = await api_client.post(f"/api/v1/agents/{aid}/enable")
        assert resp.status_code == 200
        assert resp.json()["enabled"] is True

    @pytest.mark.asyncio
    async def test_disable(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/agents", json={"name": "A"})
        aid = create_resp.json()["id"]
        resp = await api_client.post(f"/api/v1/agents/{aid}/disable")
        assert resp.status_code == 200
        assert resp.json()["enabled"] is False

    @pytest.mark.asyncio
    async def test_enable_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/agents/nonexistent/enable")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_disable_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/agents/nonexistent/disable")
        assert resp.status_code == 404
