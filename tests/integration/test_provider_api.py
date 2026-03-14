"""Integration tests for Provider API endpoints."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

# ── POST /providers ─────────────────────────────────


class TestCreateProvider:
    @pytest.mark.asyncio
    async def test_create_provider(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/providers", json={
            "name": "OpenAI",
            "type": "openai",
            "api_key": "db-secret",
            "api_key_ref": "OPENAI_API_KEY",
            "default_model_name": "gpt-4o-mini",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "OpenAI"
        assert data["slug"] == "openai"
        assert data["type"] == "openai"
        assert data["auth_mode"] == "api_key"
        assert data["default_model_name"] == "gpt-4o-mini"
        assert data["has_api_key"] is True
        assert data["enabled"] is True
        assert data["is_default"] is False
        assert data["health_status"] == "unknown"
        assert data["id"]

    @pytest.mark.asyncio
    async def test_create_default_provider(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/providers", json={
            "name": "Default P",
            "type": "anthropic",
            "is_default": True,
        })
        assert resp.status_code == 201
        assert resp.json()["is_default"] is True

    @pytest.mark.asyncio
    async def test_create_duplicate_name(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/providers", json={
            "name": "Duplicate",
            "type": "openai",
        })
        resp = await api_client.post("/api/v1/providers", json={
            "name": "Duplicate",
            "type": "openai",
        })
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_create_validation(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/providers", json={
            "name": "",
            "type": "openai",
        })
        assert resp.status_code == 422


# ── GET /providers ──────────────────────────────────


class TestListProviders:
    @pytest.mark.asyncio
    async def test_list_empty(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/providers")
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_list_providers(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/providers", json={"name": "P1", "type": "openai"})
        await api_client.post("/api/v1/providers", json={"name": "P2", "type": "anthropic"})
        resp = await api_client.get("/api/v1/providers")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    @pytest.mark.asyncio
    async def test_list_enabled_only(self, api_client: AsyncClient) -> None:
        await api_client.post("/api/v1/providers", json={"name": "Enabled", "type": "openai", "enabled": True})
        await api_client.post("/api/v1/providers", json={"name": "Disabled", "type": "openai", "enabled": False})
        resp = await api_client.get("/api/v1/providers", params={"enabled_only": True})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Enabled"


# ── GET /providers/:id ──────────────────────────────


class TestGetProvider:
    @pytest.mark.asyncio
    async def test_get_provider(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "Find Me",
            "type": "openai",
        })
        pid = create_resp.json()["id"]
        resp = await api_client.get(f"/api/v1/providers/{pid}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "Find Me"

    @pytest.mark.asyncio
    async def test_get_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/providers/nonexistent")
        assert resp.status_code == 404


# ── PATCH /providers/:id ────────────────────────────


class TestUpdateProvider:
    @pytest.mark.asyncio
    async def test_update_provider(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "Original",
            "type": "openai",
        })
        pid = create_resp.json()["id"]
        resp = await api_client.patch(f"/api/v1/providers/{pid}", json={
            "name": "Updated",
            "base_url": "https://new.api.com",
            "api_key": "updated-secret",
            "default_model_name": "gpt-4o-mini",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Updated"
        assert data["slug"] == "updated"
        assert data["base_url"] == "https://new.api.com"
        assert data["default_model_name"] == "gpt-4o-mini"
        assert data["has_api_key"] is True

    @pytest.mark.asyncio
    async def test_update_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.patch("/api/v1/providers/nonexistent", json={"name": "X"})
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_update_empty_body(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "No Update",
            "type": "openai",
        })
        pid = create_resp.json()["id"]
        resp = await api_client.patch(f"/api/v1/providers/{pid}", json={})
        assert resp.status_code == 400


# ── POST /providers/:id/enable|disable ──────────────


class TestEnableDisableProvider:
    @pytest.mark.asyncio
    async def test_enable(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "P",
            "type": "openai",
            "enabled": False,
        })
        pid = create_resp.json()["id"]
        resp = await api_client.post(f"/api/v1/providers/{pid}/enable")
        assert resp.status_code == 200
        assert resp.json()["enabled"] is True

    @pytest.mark.asyncio
    async def test_disable(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "P",
            "type": "openai",
            "enabled": True,
        })
        pid = create_resp.json()["id"]
        resp = await api_client.post(f"/api/v1/providers/{pid}/disable")
        assert resp.status_code == 200
        assert resp.json()["enabled"] is False

    @pytest.mark.asyncio
    async def test_enable_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/providers/nonexistent/enable")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_disable_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/providers/nonexistent/disable")
        assert resp.status_code == 404


# ── POST /providers/:id/set-default ─────────────────


class TestSetDefaultProvider:
    @pytest.mark.asyncio
    async def test_set_default(self, api_client: AsyncClient) -> None:
        r1 = await api_client.post("/api/v1/providers", json={
            "name": "P1",
            "type": "openai",
            "is_default": True,
        })
        r2 = await api_client.post("/api/v1/providers", json={
            "name": "P2",
            "type": "anthropic",
        })
        p1_id = r1.json()["id"]
        p2_id = r2.json()["id"]

        resp = await api_client.post(f"/api/v1/providers/{p2_id}/set-default")
        assert resp.status_code == 200
        assert resp.json()["is_default"] is True

        check = await api_client.get(f"/api/v1/providers/{p1_id}")
        assert check.json()["is_default"] is False

    @pytest.mark.asyncio
    async def test_set_default_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/providers/nonexistent/set-default")
        assert resp.status_code == 404


# ── DELETE /providers/:id ───────────────────────────


class TestDeleteProvider:
    @pytest.mark.asyncio
    async def test_delete_provider(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "Delete Me",
            "type": "openai",
        })
        pid = create_resp.json()["id"]

        delete_resp = await api_client.delete(f"/api/v1/providers/{pid}")
        assert delete_resp.status_code == 204

        get_resp = await api_client.get(f"/api/v1/providers/{pid}")
        assert get_resp.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_provider_not_found(self, api_client: AsyncClient) -> None:
        delete_resp = await api_client.delete("/api/v1/providers/nonexistent")
        assert delete_resp.status_code == 404


# ── Models ──────────────────────────────────────────


class TestProviderModels:
    @pytest.mark.asyncio
    async def test_list_models_empty(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "P",
            "type": "openai",
        })
        pid = create_resp.json()["id"]
        resp = await api_client.get(f"/api/v1/providers/{pid}/models")
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_sync_models(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "P",
            "type": "openai",
        })
        pid = create_resp.json()["id"]

        resp = await api_client.put(f"/api/v1/providers/{pid}/models", json={
            "models": [
                {"model_name": "gpt-4o", "display_name": "GPT-4o"},
                {"model_name": "gpt-4o-mini", "display_name": "GPT-4o Mini", "is_default": True},
            ],
        })
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    @pytest.mark.asyncio
    async def test_sync_models_replaces(self, api_client: AsyncClient) -> None:
        create_resp = await api_client.post("/api/v1/providers", json={
            "name": "P",
            "type": "openai",
        })
        pid = create_resp.json()["id"]

        # First sync
        await api_client.put(f"/api/v1/providers/{pid}/models", json={
            "models": [{"model_name": "old-model"}],
        })

        # Second sync replaces
        await api_client.put(f"/api/v1/providers/{pid}/models", json={
            "models": [
                {"model_name": "new-1"},
                {"model_name": "new-2"},
            ],
        })
        resp = await api_client.get(f"/api/v1/providers/{pid}/models")
        data = resp.json()
        assert len(data) == 2
        names = {m["model_name"] for m in data}
        assert names == {"new-1", "new-2"}

    @pytest.mark.asyncio
    async def test_models_not_found(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/providers/nonexistent/models")
        assert resp.status_code == 404
