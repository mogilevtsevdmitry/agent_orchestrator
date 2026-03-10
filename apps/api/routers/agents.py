"""Agent management endpoints — DB-backed CRUD."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_config, get_db
from apps.api.schemas.requests import CreateAgentRequest, UpdateAgentRequest
from apps.api.schemas.responses import AgentDetailResponse, AgentResponse
from libs.domain.config import Settings
from libs.domain.db.models import AgentModel
from libs.registry.loader import scan_agents_dir
from libs.registry.service import AgentRegistryService

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])


def _to_detail(a: AgentModel) -> AgentDetailResponse:
    return AgentDetailResponse(
        id=a.id,
        name=a.name,
        slug=a.slug,
        description=a.description,
        version=a.version,
        role=a.role,
        capabilities=a.capabilities if a.capabilities else [],
        system_prompt=a.system_prompt,
        prompt_source=a.prompt_source,
        provider_id=a.provider_id,
        model_name=a.model_name,
        temperature=a.temperature,
        max_tokens=a.max_tokens,
        enabled=a.enabled,
        tags_json=a.tags_json if a.tags_json else [],
        tool_grants=a.tool_grants if a.tool_grants else [],
        policies=a.policies if a.policies else {},
        workspace_id=a.workspace_id,
        permission_profile_id=a.permission_profile_id,
        working_directory=a.working_directory,
        root_path=a.root_path,
        quality_score=a.quality_score,
        avg_cost=a.avg_cost,
        avg_latency=a.avg_latency,
        total_runs=a.total_runs,
        created_at=a.created_at,
        updated_at=a.updated_at,
    )


def _to_legacy(a: AgentModel) -> AgentResponse:
    """Backward-compatible response for scan endpoint."""
    mp = a.model_profile or {}
    return AgentResponse(
        name=a.name,
        version=a.version,
        description=a.description,
        capabilities=a.capabilities if a.capabilities else [],
        model_name=a.model_name or mp.get("model_name", ""),
        temperature=a.temperature if a.temperature != 0.3 else mp.get("temperature", 0.3),
        max_tokens=a.max_tokens if a.max_tokens != 4096 else mp.get("max_tokens", 4096),
    )


@router.get("", response_model=list[AgentDetailResponse])
async def list_agents(
    enabled_only: bool = False,
    workspace_id: str | None = None,
    provider_id: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    svc = AgentRegistryService(db)
    agents = await svc.list_all(
        enabled_only=enabled_only,
        workspace_id=workspace_id,
        provider_id=provider_id,
    )
    return [_to_detail(a) for a in agents]


@router.post("", response_model=AgentDetailResponse, status_code=201)
async def create_agent(
    body: CreateAgentRequest,
    db: AsyncSession = Depends(get_db),
):
    svc = AgentRegistryService(db)
    try:
        agent = await svc.create(**body.model_dump())
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return _to_detail(agent)


@router.get("/{agent_id}", response_model=AgentDetailResponse)
async def get_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = AgentRegistryService(db)
    agent = await svc.get(agent_id)
    if not agent:
        raise HTTPException(404, "Agent not found")
    return _to_detail(agent)


@router.patch("/{agent_id}", response_model=AgentDetailResponse)
async def update_agent(
    agent_id: str,
    body: UpdateAgentRequest,
    db: AsyncSession = Depends(get_db),
):
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "No fields to update")

    svc = AgentRegistryService(db)
    agent = await svc.update(agent_id, **updates)
    if not agent:
        raise HTTPException(404, "Agent not found")
    return _to_detail(agent)


@router.post("/{agent_id}/enable", response_model=AgentDetailResponse)
async def enable_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = AgentRegistryService(db)
    agent = await svc.enable(agent_id)
    if not agent:
        raise HTTPException(404, "Agent not found")
    return _to_detail(agent)


@router.post("/{agent_id}/disable", response_model=AgentDetailResponse)
async def disable_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db),
):
    svc = AgentRegistryService(db)
    agent = await svc.disable(agent_id)
    if not agent:
        raise HTTPException(404, "Agent not found")
    return _to_detail(agent)


@router.post("/scan", response_model=list[AgentResponse])
async def scan_agents(config: Settings = Depends(get_config)):
    agents = scan_agents_dir(config.agents_dir)
    return [
        AgentResponse(
            name=a.name,
            version=a.version,
            description=a.description,
            capabilities=a.capabilities,
            model_name=a.model_profile.model_name,
            temperature=a.model_profile.temperature,
            max_tokens=a.model_profile.max_tokens,
        )
        for a in agents
    ]
