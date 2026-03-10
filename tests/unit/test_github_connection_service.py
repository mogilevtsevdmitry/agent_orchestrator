"""Unit tests for GitHub connection service."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest

from libs.domain.config import Settings
from libs.github.service import GitHubConnectionService


@pytest.mark.asyncio
async def test_build_oauth_authorize_url_includes_required_params(db_session) -> None:
    settings = Settings(
        database_url="sqlite+aiosqlite://",
        github_client_id="client-123",
        github_client_secret="secret-123",
        github_oauth_scope="repo read:user",
    )
    service = GitHubConnectionService(db_session, settings)

    url = service.build_oauth_authorize_url(
        redirect_uri="http://localhost:5173/settings",
        state="state-abc",
    )

    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc == "github.com"
    assert parsed.path == "/login/oauth/authorize"
    assert query["client_id"] == ["client-123"]
    assert query["scope"] == ["repo read:user"]
    assert query["redirect_uri"] == ["http://localhost:5173/settings"]
    assert query["state"] == ["state-abc"]


@pytest.mark.asyncio
async def test_exchange_code_creates_connection(db_session, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        database_url="sqlite+aiosqlite://",
        github_client_id="client-123",
        github_client_secret="secret-123",
    )
    service = GitHubConnectionService(db_session, settings)

    async def fake_exchange(*, code: str, redirect_uri: str | None):
        assert code == "oauth-code"
        assert redirect_uri == "http://localhost:5173/settings"
        return {
            "access_token": "token-1",
            "token_type": "bearer",
            "scope": "repo read:user",
        }

    async def fake_user(_access_token: str):
        return {
            "id": 101,
            "login": "octocat",
            "name": "The Octocat",
            "avatar_url": "https://avatars.githubusercontent.com/u/1?v=4",
            "html_url": "https://github.com/octocat",
            "type": "User",
            "site_admin": False,
        }

    monkeypatch.setattr(service, "_exchange_code_for_token", fake_exchange)
    monkeypatch.setattr(service, "_fetch_authenticated_user", fake_user)

    connection = await service.exchange_code(
        code="oauth-code",
        redirect_uri="http://localhost:5173/settings",
    )

    assert connection.github_user_id == 101
    assert connection.login == "octocat"
    assert connection.access_token == "token-1"

    rows = await service.list_all()
    assert len(rows) == 1
    assert rows[0].login == "octocat"


@pytest.mark.asyncio
async def test_exchange_code_updates_existing_connection(db_session, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        database_url="sqlite+aiosqlite://",
        github_client_id="client-123",
        github_client_secret="secret-123",
    )
    service = GitHubConnectionService(db_session, settings)

    async def first_exchange(*, code: str, redirect_uri: str | None):
        assert code == "code-1"
        assert redirect_uri is None
        return {"access_token": "token-1", "token_type": "bearer", "scope": "repo"}

    async def second_exchange(*, code: str, redirect_uri: str | None):
        assert code == "code-2"
        assert redirect_uri is None
        return {"access_token": "token-2", "token_type": "bearer", "scope": "repo read:user"}

    async def user_profile(_access_token: str):
        return {
            "id": 202,
            "login": "maintainer",
            "name": "Maintainer",
            "avatar_url": "",
            "html_url": "https://github.com/maintainer",
            "type": "User",
            "site_admin": False,
        }

    monkeypatch.setattr(service, "_fetch_authenticated_user", user_profile)

    monkeypatch.setattr(service, "_exchange_code_for_token", first_exchange)
    first = await service.exchange_code(code="code-1")

    monkeypatch.setattr(service, "_exchange_code_for_token", second_exchange)
    second = await service.exchange_code(code="code-2")

    rows = await service.list_all()
    assert len(rows) == 1
    assert first.id == second.id
    assert second.access_token == "token-2"
    assert second.scope == "repo read:user"


@pytest.mark.asyncio
async def test_exchange_code_resolves_scope_from_api_when_missing_in_token(
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        database_url="sqlite+aiosqlite://",
        github_client_id="client-123",
        github_client_secret="secret-123",
    )
    service = GitHubConnectionService(db_session, settings)

    async def fake_exchange(*, code: str, redirect_uri: str | None):
        assert code == "oauth-code"
        assert redirect_uri is None
        return {"access_token": "token-1", "token_type": "bearer", "scope": ""}

    async def fake_user(_access_token: str):
        return {
            "id": 303,
            "login": "scope-fallback",
            "name": "Scope Fallback",
            "avatar_url": "",
            "html_url": "https://github.com/scope-fallback",
            "type": "User",
            "site_admin": False,
        }

    async def fake_scopes(_access_token: str):
        return "repo, read:user"

    monkeypatch.setattr(service, "_exchange_code_for_token", fake_exchange)
    monkeypatch.setattr(service, "_fetch_authenticated_user", fake_user)
    monkeypatch.setattr(service, "_fetch_token_scopes", fake_scopes)

    connection = await service.exchange_code(code="oauth-code")

    assert connection.login == "scope-fallback"
    assert connection.scope == "repo, read:user"
