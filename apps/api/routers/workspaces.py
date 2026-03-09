"""Workspace management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db
from apps.api.schemas.requests import CreateWorkspaceRequest, UpdateWorkspaceRequest
from apps.api.schemas.responses import (
    WorkspaceResponse,
    WorkspaceScanResponse,
    WorkspaceValidationResponse,
)
from libs.workspace.service import WorkspaceService

router = APIRouter(prefix="/api/v1/workspaces", tags=["workspaces"])


def _to_response(ws: "WorkspaceModel") -> WorkspaceResponse:  # type: ignore[name-defined]  # noqa: F821
    return WorkspaceResponse(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        status=ws.status,
        root_directory=ws.root_directory,
        agents_directory=ws.agents_directory,
        documents_directory=ws.documents_directory,
        artifacts_directory=ws.artifacts_directory,
        logs_directory=ws.logs_directory,
        default_provider_id=ws.default_provider_id,
        default_permission_profile_id=ws.default_permission_profile_id,
        is_default=ws.is_default,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
    )


@router.get("", response_model=list[WorkspaceResponse])
async def list_workspaces(
    include_archived: bool = False,
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceResponse]:
    svc = WorkspaceService(db)
    workspaces = await svc.list_all(include_archived=include_archived)
    return [_to_response(ws) for ws in workspaces]


@router.post("", response_model=WorkspaceResponse, status_code=201)
async def create_workspace(
    body: CreateWorkspaceRequest,
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    svc = WorkspaceService(db)

    # Check name uniqueness
    existing = await svc.get_by_slug(body.name.lower().replace(" ", "-"))
    if existing:
        raise HTTPException(status_code=409, detail="Workspace with this name already exists")

    ws = await svc.create(
        name=body.name,
        root_directory=body.root_directory,
        agents_directory=body.agents_directory,
        description=body.description,
        documents_directory=body.documents_directory,
        artifacts_directory=body.artifacts_directory,
        logs_directory=body.logs_directory,
        is_default=body.is_default,
    )
    return _to_response(ws)


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: str,
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    svc = WorkspaceService(db)
    ws = await svc.get(workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return _to_response(ws)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: str,
    body: UpdateWorkspaceRequest,
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    svc = WorkspaceService(db)
    update_data = body.model_dump(exclude_none=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields to update")

    ws = await svc.update(workspace_id, **update_data)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return _to_response(ws)


@router.post("/{workspace_id}/scan", response_model=WorkspaceScanResponse)
async def scan_workspace(
    workspace_id: str,
    db: AsyncSession = Depends(get_db),
) -> WorkspaceScanResponse:
    svc = WorkspaceService(db)
    ws = await svc.get(workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")

    agents_found = await svc.scan_agents(workspace_id)
    return WorkspaceScanResponse(agents_found=agents_found)


@router.post("/{workspace_id}/validate", response_model=WorkspaceValidationResponse)
async def validate_workspace(
    workspace_id: str,
    db: AsyncSession = Depends(get_db),
) -> WorkspaceValidationResponse:
    svc = WorkspaceService(db)
    ws = await svc.get(workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")

    errors = svc.validate_paths(ws)
    return WorkspaceValidationResponse(valid=len(errors) == 0, errors=errors)


@router.post("/{workspace_id}/set-default", response_model=WorkspaceResponse)
async def set_default_workspace(
    workspace_id: str,
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    svc = WorkspaceService(db)
    ws = await svc.set_default(workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return _to_response(ws)
