"""GitHub OAuth connection service."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

import httpx
from sqlalchemy import select

from libs.domain.db.models import GitHubConnectionModel

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from libs.domain.config import Settings


class GitHubConnectionService:
    """Manage GitHub OAuth connections and API calls."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def list_all(self) -> list[GitHubConnectionModel]:
        result = await self.session.execute(
            select(GitHubConnectionModel).order_by(GitHubConnectionModel.created_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, connection_id: str) -> GitHubConnectionModel | None:
        result = await self.session.execute(
            select(GitHubConnectionModel).where(GitHubConnectionModel.id == connection_id)
        )
        return result.scalar_one_or_none()

    async def delete(self, connection_id: str) -> bool:
        connection = await self.get(connection_id)
        if not connection:
            return False
        await self.session.delete(connection)
        await self.session.commit()
        return True

    def build_oauth_authorize_url(
        self,
        *,
        redirect_uri: str | None = None,
        state: str | None = None,
        scope: str | None = None,
    ) -> str:
        if not self.settings.github_client_id:
            raise ValueError("GitHub OAuth is not configured: missing github_client_id")

        params: dict[str, str] = {
            "client_id": self.settings.github_client_id,
            "scope": scope or self.settings.github_oauth_scope,
        }
        if redirect_uri:
            params["redirect_uri"] = redirect_uri
        if state:
            params["state"] = state

        query = str(httpx.QueryParams(params))
        return f"https://github.com/login/oauth/authorize?{query}"

    async def exchange_code(
        self,
        *,
        code: str,
        redirect_uri: str | None = None,
    ) -> GitHubConnectionModel:
        token_data = await self._exchange_code_for_token(code=code, redirect_uri=redirect_uri)
        access_token = str(token_data.get("access_token", "")).strip()
        if not access_token:
            error_hint = token_data.get("error_description") or token_data.get("error") or "empty access token"
            raise ValueError(f"GitHub token exchange failed: {error_hint}")

        user = await self._fetch_authenticated_user(access_token)
        resolved_scope = str(token_data.get("scope") or "").strip()
        if not resolved_scope:
            resolved_scope = await self._fetch_token_scopes(access_token)
        github_user_id = int(user.get("id"))
        login = str(user.get("login", "")).strip()
        if not login:
            raise ValueError("GitHub user profile missing login")

        existing = await self._get_by_github_user_id(github_user_id)
        if not existing:
            existing = await self._get_by_login(login)

        if existing:
            existing.login = login
            existing.name = str(user.get("name") or "")
            existing.avatar_url = str(user.get("avatar_url") or "")
            existing.html_url = str(user.get("html_url") or "")
            existing.access_token = access_token
            existing.token_type = str(token_data.get("token_type") or "bearer")
            existing.scope = resolved_scope
            existing.metadata_json = {
                "github_response": {
                    "type": user.get("type"),
                    "site_admin": bool(user.get("site_admin", False)),
                }
            }
            await self.session.commit()
            await self.session.refresh(existing)
            return existing

        connection = GitHubConnectionModel(
            id=str(uuid.uuid4()),
            github_user_id=github_user_id,
            login=login,
            name=str(user.get("name") or ""),
            avatar_url=str(user.get("avatar_url") or ""),
            html_url=str(user.get("html_url") or ""),
            access_token=access_token,
            token_type=str(token_data.get("token_type") or "bearer"),
            scope=resolved_scope,
            metadata_json={
                "github_response": {
                    "type": user.get("type"),
                    "site_admin": bool(user.get("site_admin", False)),
                }
            },
        )
        self.session.add(connection)
        await self.session.commit()
        await self.session.refresh(connection)
        return connection

    async def list_repositories(
        self,
        connection_id: str,
        *,
        per_page: int = 100,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        connection = await self.get(connection_id)
        if not connection:
            raise ValueError("GitHub connection not found")

        per_page = min(max(per_page, 1), 100)
        page = max(page, 1)

        headers = {
            "Authorization": f"Bearer {connection.access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-orchestrator",
        }
        params = {
            "per_page": str(per_page),
            "page": str(page),
            "sort": "updated",
            "direction": "desc",
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                "https://api.github.com/user/repos",
                headers=headers,
                params=params,
            )

        if response.status_code >= 400:
            raise ValueError(self._github_error(response))

        repos = response.json()
        if not isinstance(repos, list):
            return []

        normalized: list[dict[str, Any]] = []
        for repo in repos:
            if not isinstance(repo, dict):
                continue
            owner = repo.get("owner") if isinstance(repo.get("owner"), dict) else {}
            normalized.append(
                {
                    "id": repo.get("id"),
                    "name": repo.get("name") or "",
                    "full_name": repo.get("full_name") or "",
                    "private": bool(repo.get("private", False)),
                    "default_branch": repo.get("default_branch") or "",
                    "html_url": repo.get("html_url") or "",
                    "clone_url": repo.get("clone_url") or "",
                    "ssh_url": repo.get("ssh_url") or "",
                    "updated_at": repo.get("updated_at"),
                    "owner_login": owner.get("login") if isinstance(owner, dict) else "",
                }
            )
        return normalized

    async def _exchange_code_for_token(self, *, code: str, redirect_uri: str | None) -> dict[str, Any]:
        if not self.settings.github_client_id or not self.settings.github_client_secret:
            raise ValueError("GitHub OAuth is not configured: missing client_id/client_secret")

        payload: dict[str, str] = {
            "client_id": self.settings.github_client_id,
            "client_secret": self.settings.github_client_secret,
            "code": code,
        }
        if redirect_uri:
            payload["redirect_uri"] = redirect_uri

        headers = {
            "Accept": "application/json",
            "User-Agent": "agent-orchestrator",
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://github.com/login/oauth/access_token",
                headers=headers,
                data=payload,
            )

        if response.status_code >= 400:
            raise ValueError(self._github_error(response))
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("GitHub token exchange returned invalid response")
        return data

    async def _fetch_authenticated_user(self, access_token: str) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-orchestrator",
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                "https://api.github.com/user",
                headers=headers,
            )

        if response.status_code >= 400:
            raise ValueError(self._github_error(response))
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("GitHub user profile returned invalid response")
        return data

    async def _fetch_token_scopes(self, access_token: str) -> str:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-orchestrator",
        }

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.get(
                    "https://api.github.com/user",
                    headers=headers,
                )
            if response.status_code >= 400:
                return ""
            raw_scopes = response.headers.get("X-OAuth-Scopes", "")
            return str(raw_scopes).strip()
        except Exception:
            return ""

    async def _get_by_github_user_id(self, github_user_id: int) -> GitHubConnectionModel | None:
        result = await self.session.execute(
            select(GitHubConnectionModel).where(GitHubConnectionModel.github_user_id == github_user_id)
        )
        return result.scalar_one_or_none()

    async def _get_by_login(self, login: str) -> GitHubConnectionModel | None:
        result = await self.session.execute(
            select(GitHubConnectionModel).where(GitHubConnectionModel.login == login)
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _github_error(response: httpx.Response) -> str:
        try:
            payload = response.json()
        except Exception:
            payload = None

        if isinstance(payload, dict):
            message = payload.get("error_description") or payload.get("error") or payload.get("message")
            if message:
                return f"GitHub API error ({response.status_code}): {message}"
        return f"GitHub API error ({response.status_code})"
