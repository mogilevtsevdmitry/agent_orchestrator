"""Tests for REST API endpoints."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from apps.api.dependencies import get_config
from apps.api.main import app

EXAMPLES_DIR = Path(__file__).parent.parent.parent / "docs" / "examples"


def _mock_settings():
    settings = MagicMock()
    settings.agents_dir = EXAMPLES_DIR
    settings.database_url = "sqlite+aiosqlite://"
    settings.litellm_api_base = "http://localhost:4000"
    settings.litellm_api_key = ""
    return settings


@pytest_asyncio.fixture
async def client():
    mock_cfg = _mock_settings()
    app.dependency_overrides[get_config] = lambda: mock_cfg
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_list_agents(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/agents")
    assert resp.status_code == 200
    agents = resp.json()
    assert len(agents) == 2
    names = {a["name"] for a in agents}
    assert names == {"developer", "reviewer"}


@pytest.mark.asyncio
async def test_get_agent(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/agents/developer")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "developer"
    assert "coding" in data["capabilities"]


@pytest.mark.asyncio
async def test_get_agent_not_found(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/agents/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_scan_agents(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/agents/scan")
    assert resp.status_code == 200
    agents = resp.json()
    assert len(agents) == 2
