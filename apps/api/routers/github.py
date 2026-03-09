"""GitHub OAuth connection API router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_config, get_db
from apps.api.schemas.requests import GitHubOAuthExchangeRequest
from apps.api.schemas.responses import (
    GitHubConnectionResponse,
    GitHubOAuthUrlResponse,
    GitHubRepositoryResponse,
)
from libs.domain.config import Settings
from libs.domain.db.models import GitHubConnectionModel
from libs.github.service import GitHubConnectionService

router = APIRouter(prefix="/api/v1/github", tags=["github"])


def _to_connection_response(model: GitHubConnectionModel) -> GitHubConnectionResponse:
    return GitHubConnectionResponse(
        id=model.id,
        github_user_id=model.github_user_id,
        login=model.login,
        name=model.name,
        avatar_url=model.avatar_url,
        html_url=model.html_url,
        token_type=model.token_type,
        scope=model.scope,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


@router.get("/oauth/url", response_model=GitHubOAuthUrlResponse)
async def get_github_oauth_url(
    redirect_uri: str | None = Query(default=None),
    state: str | None = Query(default=None),
    scope: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_config),
):
    service = GitHubConnectionService(db, settings)
    try:
        authorize_url = service.build_oauth_authorize_url(
            redirect_uri=redirect_uri,
            state=state,
            scope=scope,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return GitHubOAuthUrlResponse(authorize_url=authorize_url)


@router.post("/oauth/exchange", response_model=GitHubConnectionResponse)
async def exchange_github_oauth_code(
    body: GitHubOAuthExchangeRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_config),
):
    service = GitHubConnectionService(db, settings)
    try:
        connection = await service.exchange_code(
            code=body.code,
            redirect_uri=body.redirect_uri,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _to_connection_response(connection)


@router.get("/connections", response_model=list[GitHubConnectionResponse])
async def list_github_connections(
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_config),
):
    service = GitHubConnectionService(db, settings)
    connections = await service.list_all()
    return [_to_connection_response(c) for c in connections]


@router.get("/connections/{connection_id}/repositories", response_model=list[GitHubRepositoryResponse])
async def list_github_repositories(
    connection_id: str,
    per_page: int = Query(default=50, ge=1, le=100),
    page: int = Query(default=1, ge=1),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_config),
):
    service = GitHubConnectionService(db, settings)
    try:
        repos = await service.list_repositories(connection_id, per_page=per_page, page=page)
    except ValueError as exc:
        message = str(exc)
        status_code = 404 if "not found" in message.lower() else 400
        raise HTTPException(status_code=status_code, detail=message) from exc
    return [GitHubRepositoryResponse(**repo) for repo in repos]


@router.delete("/connections/{connection_id}", status_code=204)
async def delete_github_connection(
    connection_id: str,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_config),
):
    service = GitHubConnectionService(db, settings)
    deleted = await service.delete(connection_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="GitHub connection not found")
    return Response(status_code=204)
