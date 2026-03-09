"""Tests for API security middleware (auth + RBAC)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from apps.api.dependencies import get_config
from apps.api.main import app
from libs.domain.config import Settings

EXAMPLES_DIR = Path(__file__).parent.parent.parent / "docs" / "examples"


@pytest_asyncio.fixture
async def auth_client():
    original_settings = getattr(app.state, "settings", None)
    app.state.settings = Settings(
        auth_enabled=True,
        api_keys="user-key",
        admin_api_keys="admin-key",
        default_tenant_id="tenant-default",
    )
    app.dependency_overrides[get_config] = lambda: SimpleNamespace(agents_dir=EXAMPLES_DIR)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()
    app.state.settings = original_settings


@pytest.mark.asyncio
async def test_missing_api_key_returns_401(auth_client: AsyncClient) -> None:
    resp = await auth_client.post("/api/v1/agents/scan")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_viewer_cannot_write(auth_client: AsyncClient) -> None:
    resp = await auth_client.post(
        "/api/v1/agents/scan",
        headers={"x-api-key": "user-key", "x-user-roles": "viewer"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_key_can_write(auth_client: AsyncClient) -> None:
    resp = await auth_client.post(
        "/api/v1/agents/scan",
        headers={"x-api-key": "admin-key"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2


@pytest.mark.asyncio
async def test_operator_cannot_approve(auth_client: AsyncClient) -> None:
    resp = await auth_client.post(
        "/api/v1/approvals/non-existent/approve",
        json={"reviewer": "u", "comment": ""},
        headers={"x-api-key": "user-key", "x-user-roles": "operator"},
    )
    assert resp.status_code == 403
