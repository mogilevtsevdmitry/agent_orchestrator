"""Permission profiles API router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db
from apps.api.schemas.requests import (
    CreatePermissionProfileRequest,
    UpdatePermissionProfileRequest,
)
from apps.api.schemas.responses import PermissionProfileResponse
from libs.domain.db.models import PermissionProfileModel
from libs.permissions.service import PermissionProfileService

router = APIRouter(prefix="/api/v1/permission-profiles", tags=["permissions"])


def _to_response(p: PermissionProfileModel) -> PermissionProfileResponse:
    return PermissionProfileResponse(
        id=p.id,
        name=p.name,
        slug=p.slug,
        description=p.description,
        file_read_scope=p.file_read_scope,
        file_write_scope=p.file_write_scope,
        allowed_directories_json=p.allowed_directories_json if p.allowed_directories_json else [],
        network_access_mode=p.network_access_mode,
        allowed_domains_json=p.allowed_domains_json if p.allowed_domains_json else [],
        shell_access=p.shell_access,
        tool_access_mode=p.tool_access_mode,
        allowed_tools_json=p.allowed_tools_json if p.allowed_tools_json else [],
        requires_approval_for_write=p.requires_approval_for_write,
        requires_approval_for_network=p.requires_approval_for_network,
        enabled=p.enabled,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


@router.get("", response_model=list[PermissionProfileResponse])
async def list_profiles(
    enabled_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    svc = PermissionProfileService(db)
    profiles = await svc.list_all(enabled_only=enabled_only)
    return [_to_response(p) for p in profiles]


@router.post("", response_model=PermissionProfileResponse, status_code=201)
async def create_profile(
    body: CreatePermissionProfileRequest,
    db: AsyncSession = Depends(get_db),
):
    svc = PermissionProfileService(db)
    from libs.permissions.service import _slugify

    existing = await svc.get_by_slug(_slugify(body.name))
    if existing:
        raise HTTPException(409, f"Profile with name '{body.name}' already exists")

    profile = await svc.create(
        name=body.name,
        description=body.description,
        file_read_scope=body.file_read_scope,
        file_write_scope=body.file_write_scope,
        allowed_directories_json=body.allowed_directories_json,
        network_access_mode=body.network_access_mode,
        allowed_domains_json=body.allowed_domains_json,
        shell_access=body.shell_access,
        tool_access_mode=body.tool_access_mode,
        allowed_tools_json=body.allowed_tools_json,
        requires_approval_for_write=body.requires_approval_for_write,
        requires_approval_for_network=body.requires_approval_for_network,
        enabled=body.enabled,
    )
    return _to_response(profile)


@router.get("/{profile_id}", response_model=PermissionProfileResponse)
async def get_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = PermissionProfileService(db)
    profile = await svc.get(profile_id)
    if not profile:
        raise HTTPException(404, "Permission profile not found")
    return _to_response(profile)


@router.patch("/{profile_id}", response_model=PermissionProfileResponse)
async def update_profile(
    profile_id: str,
    body: UpdatePermissionProfileRequest,
    db: AsyncSession = Depends(get_db),
):
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "No fields to update")

    svc = PermissionProfileService(db)
    profile = await svc.update(profile_id, **updates)
    if not profile:
        raise HTTPException(404, "Permission profile not found")
    return _to_response(profile)


@router.post("/{profile_id}/enable", response_model=PermissionProfileResponse)
async def enable_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = PermissionProfileService(db)
    profile = await svc.enable(profile_id)
    if not profile:
        raise HTTPException(404, "Permission profile not found")
    return _to_response(profile)


@router.post("/{profile_id}/disable", response_model=PermissionProfileResponse)
async def disable_profile(
    profile_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = PermissionProfileService(db)
    profile = await svc.disable(profile_id)
    if not profile:
        raise HTTPException(404, "Permission profile not found")
    return _to_response(profile)
