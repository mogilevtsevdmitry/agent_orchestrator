"""Provider management API router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_db
from apps.api.schemas.requests import CreateProviderRequest, SyncModelsRequest, UpdateProviderRequest
from apps.api.schemas.responses import (
    ProviderModelResponse,
    ProviderResponse,
    ProviderTestResponse,
)
from libs.domain.db.models import ProviderModel, ProviderModelModel
from libs.providers.service import ProviderService

router = APIRouter(prefix="/api/v1/providers", tags=["providers"])


async def _to_response(p: ProviderModel, svc: ProviderService) -> ProviderResponse:
    return ProviderResponse(
        id=p.id,
        name=p.name,
        slug=p.slug,
        type=p.type,
        base_url=p.base_url,
        auth_mode=p.auth_mode,
        api_key_ref=p.api_key_ref,
        default_model_name=await svc.get_default_model_name(p.id),
        has_api_key=bool((p.api_key or "").strip()),
        enabled=p.enabled,
        is_default=p.is_default,
        health_status=p.health_status,
        last_health_check_at=p.last_health_check_at,
        last_health_error=p.last_health_error,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


def _model_to_response(m: ProviderModelModel) -> ProviderModelResponse:
    return ProviderModelResponse(
        id=m.id,
        provider_id=m.provider_id,
        model_name=m.model_name,
        display_name=m.display_name,
        enabled=m.enabled,
        is_default=m.is_default,
        metadata_json=m.metadata_json if m.metadata_json else {},
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


@router.get("", response_model=list[ProviderResponse])
async def list_providers(
    enabled_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    providers = await svc.list_all(enabled_only=enabled_only)
    return [await _to_response(p, svc) for p in providers]


@router.post("", response_model=ProviderResponse, status_code=201)
async def create_provider(
    body: CreateProviderRequest,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    # Check slug uniqueness
    from libs.providers.service import _slugify

    existing = await svc.get_by_slug(_slugify(body.name))
    if existing:
        raise HTTPException(409, f"Provider with name '{body.name}' already exists")

    provider = await svc.create(
        name=body.name,
        type=body.type,
        base_url=body.base_url,
        auth_mode=body.auth_mode,
        api_key=body.api_key,
        api_key_ref=body.api_key_ref,
        default_model_name=body.default_model_name,
        enabled=body.enabled,
        is_default=body.is_default,
    )
    return await _to_response(provider, svc)


@router.get("/{provider_id}", response_model=ProviderResponse)
async def get_provider(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    provider = await svc.get(provider_id)
    if not provider:
        raise HTTPException(404, "Provider not found")
    return await _to_response(provider, svc)


@router.patch("/{provider_id}", response_model=ProviderResponse)
async def update_provider(
    provider_id: str,
    body: UpdateProviderRequest,
    db: AsyncSession = Depends(get_db),
):
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "No fields to update")

    svc = ProviderService(db)
    provider = await svc.update(provider_id, **updates)
    if not provider:
        raise HTTPException(404, "Provider not found")
    return await _to_response(provider, svc)


@router.post("/{provider_id}/test", response_model=ProviderTestResponse)
async def test_provider(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    provider = await svc.get(provider_id)
    if not provider:
        raise HTTPException(404, "Provider not found")
    result = await svc.test_connection(provider_id)
    return ProviderTestResponse(**result)


@router.post("/{provider_id}/enable", response_model=ProviderResponse)
async def enable_provider(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    provider = await svc.enable(provider_id)
    if not provider:
        raise HTTPException(404, "Provider not found")
    return await _to_response(provider, svc)


@router.post("/{provider_id}/disable", response_model=ProviderResponse)
async def disable_provider(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    provider = await svc.disable(provider_id)
    if not provider:
        raise HTTPException(404, "Provider not found")
    return await _to_response(provider, svc)


@router.post("/{provider_id}/set-default", response_model=ProviderResponse)
async def set_default_provider(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    provider = await svc.set_default(provider_id)
    if not provider:
        raise HTTPException(404, "Provider not found")
    return await _to_response(provider, svc)


@router.delete("/{provider_id}", status_code=204)
async def delete_provider(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    deleted = await svc.delete(provider_id)
    if not deleted:
        raise HTTPException(404, "Provider not found")
    return Response(status_code=204)


@router.get("/{provider_id}/models", response_model=list[ProviderModelResponse])
async def list_provider_models(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    provider = await svc.get(provider_id)
    if not provider:
        raise HTTPException(404, "Provider not found")
    models = await svc.list_models(provider_id)
    return [_model_to_response(m) for m in models]


@router.put("/{provider_id}/models", response_model=list[ProviderModelResponse])
async def sync_provider_models(
    provider_id: str,
    body: SyncModelsRequest,
    db: AsyncSession = Depends(get_db),
):
    svc = ProviderService(db)
    provider = await svc.get(provider_id)
    if not provider:
        raise HTTPException(404, "Provider not found")

    models_data = [m.model_dump() for m in body.models]
    synced = await svc.sync_models(provider_id, models_data)
    return [_model_to_response(m) for m in synced]
