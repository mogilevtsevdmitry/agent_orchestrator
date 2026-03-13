"""Tests for generic GitHub delivery lifecycle actions."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from libs.engine.executor import ExecutionError, SequentialExecutor


def _response(method: str, url: str, status_code: int, payload: object | None = None) -> httpx.Response:
    request = httpx.Request(method, url)
    if payload is None:
        return httpx.Response(status_code, request=request)
    return httpx.Response(status_code, request=request, json=payload)


class FakeGitHubClient:
    def __init__(self, routes: dict[tuple[str, str], list[httpx.Response]]):
        self._routes = {key: list(values) for key, values in routes.items()}
        self.calls: list[tuple[str, str, dict | None]] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, url: str, *, headers=None, params=None):
        self.calls.append(("GET", url, params))
        return self._routes[("GET", url)].pop(0)

    async def post(self, url: str, *, headers=None, json=None):
        self.calls.append(("POST", url, json))
        return self._routes[("POST", url)].pop(0)

    async def put(self, url: str, *, headers=None, json=None):
        self.calls.append(("PUT", url, json))
        return self._routes[("PUT", url)].pop(0)

    async def patch(self, url: str, *, headers=None, json=None):
        self.calls.append(("PATCH", url, json))
        return self._routes[("PATCH", url)].pop(0)


def _patch_client(monkeypatch, client: FakeGitHubClient) -> None:
    monkeypatch.setattr(httpx, "AsyncClient", lambda timeout=30.0: client)


def _executor() -> SequentialExecutor:
    return SequentialExecutor(AsyncMock(), AsyncMock())


@pytest.mark.asyncio
async def test_github_pr_create_commits_generic_files(monkeypatch):
    executor = _executor()
    monkeypatch.setattr(executor, "_get_github_connection_or_raise", AsyncMock(return_value=SimpleNamespace(access_token="token")))
    monkeypatch.setattr(executor, "_resolve_github_target", lambda **kwargs: ("acme", "platform"))

    client = FakeGitHubClient(
        {
            ("GET", "https://api.github.com/repos/acme/platform"): [
                _response("GET", "https://api.github.com/repos/acme/platform", 200, {"default_branch": "main"})
            ],
            ("GET", "https://api.github.com/repos/acme/platform/git/ref/heads%2Fmain"): [
                _response("GET", "https://api.github.com/repos/acme/platform/git/ref/heads%2Fmain", 200, {"object": {"sha": "base-sha"}})
            ],
            ("POST", "https://api.github.com/repos/acme/platform/git/refs"): [
                _response("POST", "https://api.github.com/repos/acme/platform/git/refs", 201, {"ref": "refs/heads/ao/run"})
            ],
            ("GET", "https://api.github.com/repos/acme/platform/contents/docs%2Fguide.md"): [
                _response("GET", "https://api.github.com/repos/acme/platform/contents/docs%2Fguide.md", 404)
            ],
            ("PUT", "https://api.github.com/repos/acme/platform/contents/docs%2Fguide.md"): [
                _response("PUT", "https://api.github.com/repos/acme/platform/contents/docs%2Fguide.md", 200, {"content": {"path": "docs/guide.md"}})
            ],
            ("POST", "https://api.github.com/repos/acme/platform/pulls"): [
                _response("POST", "https://api.github.com/repos/acme/platform/pulls", 201, {"html_url": "https://github.com/acme/platform/pull/7", "number": 7})
            ],
        }
    )
    _patch_client(monkeypatch, client)

    run = MagicMock(id="run-1", user_task="Create PR")
    step = MagicMock(order=0, instruction="Open pull request")
    result = await executor._action_github_pr_create(
        run=run,
        step_model=step,
        action={
            "repository": "acme/platform",
            "branch": "ao/run",
            "title": "Update guide",
            "body": "PR body",
            "files": [{"path": "docs/guide.md", "content": "# Guide"}],
        },
        llm_content="",
        prior_outputs=[],
    )

    assert result["pr_number"] == 7
    assert result["committed_files"] == [{"path": "docs/guide.md", "operation": "created"}]
    assert any(url.endswith("/contents/docs%2Fguide.md") for method, url, _ in client.calls if method == "PUT")


@pytest.mark.asyncio
async def test_github_branch_create_reuses_existing_branch(monkeypatch):
    executor = _executor()
    monkeypatch.setattr(executor, "_get_github_connection_or_raise", AsyncMock(return_value=SimpleNamespace(access_token="token")))
    monkeypatch.setattr(executor, "_resolve_github_target", lambda **kwargs: ("acme", "platform"))

    client = FakeGitHubClient(
        {
            ("GET", "https://api.github.com/repos/acme/platform"): [
                _response("GET", "https://api.github.com/repos/acme/platform", 200, {"default_branch": "main"})
            ],
            ("GET", "https://api.github.com/repos/acme/platform/git/ref/heads%2Fmain"): [
                _response("GET", "https://api.github.com/repos/acme/platform/git/ref/heads%2Fmain", 200, {"object": {"sha": "base-sha"}})
            ],
            ("POST", "https://api.github.com/repos/acme/platform/git/refs"): [
                _response("POST", "https://api.github.com/repos/acme/platform/git/refs", 422, {"message": "Reference already exists"})
            ],
            ("GET", "https://api.github.com/repos/acme/platform/git/ref/heads%2Fao%2Frun"): [
                _response("GET", "https://api.github.com/repos/acme/platform/git/ref/heads%2Fao%2Frun", 200, {"object": {"sha": "branch-sha"}})
            ],
        }
    )
    _patch_client(monkeypatch, client)

    run = MagicMock()
    result = await executor._action_github_branch_create(
        run=run,
        action={"repository": "acme/platform", "branch": "ao/run"},
    )

    assert result["branch_created"] is False
    assert result["branch_name"] == "ao/run"


@pytest.mark.asyncio
async def test_github_checks_read_returns_success(monkeypatch):
    executor = _executor()
    monkeypatch.setattr(executor, "_get_github_connection_or_raise", AsyncMock(return_value=SimpleNamespace(access_token="token")))
    monkeypatch.setattr(executor, "_resolve_github_target", lambda **kwargs: ("acme", "platform"))

    client = FakeGitHubClient(
        {
            ("GET", "https://api.github.com/repos/acme/platform/pulls/12"): [
                _response("GET", "https://api.github.com/repos/acme/platform/pulls/12", 200, {"head": {"sha": "abc123", "ref": "ao/run"}})
            ],
            ("GET", "https://api.github.com/repos/acme/platform/commits/abc123/status"): [
                _response("GET", "https://api.github.com/repos/acme/platform/commits/abc123/status", 200, {"state": "success"})
            ],
            ("GET", "https://api.github.com/repos/acme/platform/commits/abc123/check-runs"): [
                _response(
                    "GET",
                    "https://api.github.com/repos/acme/platform/commits/abc123/check-runs",
                    200,
                    {"check_runs": [{"name": "ci", "status": "completed", "conclusion": "success", "html_url": "https://ci"}]},
                )
            ],
        }
    )
    _patch_client(monkeypatch, client)

    result = await executor._action_github_checks_read(
        run=MagicMock(),
        action={"repository": "acme/platform", "pr_number": 12},
    )

    assert result["combined_state"] == "success"
    assert result["total_checks"] == 1


@pytest.mark.asyncio
async def test_github_pr_merge_blocks_when_checks_not_green(monkeypatch):
    executor = _executor()
    monkeypatch.setattr(executor, "_get_github_connection_or_raise", AsyncMock(return_value=SimpleNamespace(access_token="token")))
    monkeypatch.setattr(executor, "_resolve_github_target", lambda **kwargs: ("acme", "platform"))
    monkeypatch.setattr(
        executor,
        "_action_github_checks_read",
        AsyncMock(return_value={"combined_state": "pending"}),
    )

    with pytest.raises(ExecutionError, match="required checks are not green"):
        await executor._action_github_pr_merge(
            run=MagicMock(),
            action={"repository": "acme/platform", "pr_number": 12, "require_green_checks": True},
        )
