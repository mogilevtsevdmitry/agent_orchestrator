"""Agent management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from apps.api.dependencies import get_config
from apps.api.schemas.responses import AgentResponse
from libs.domain.config import Settings
from libs.registry.loader import load_agent_from_dir, scan_agents_dir

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])


@router.get("", response_model=list[AgentResponse])
async def list_agents(config: Settings = Depends(get_config)) -> list[AgentResponse]:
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


@router.get("/{name}", response_model=AgentResponse)
async def get_agent(name: str, config: Settings = Depends(get_config)) -> AgentResponse:
    agent_dir = config.agents_dir / name
    if not agent_dir.exists():
        raise HTTPException(status_code=404, detail=f"Agent '{name}' not found")

    a = load_agent_from_dir(agent_dir)
    return AgentResponse(
        name=a.name,
        version=a.version,
        description=a.description,
        capabilities=a.capabilities,
        model_name=a.model_profile.model_name,
        temperature=a.model_profile.temperature,
        max_tokens=a.model_profile.max_tokens,
    )


@router.post("/scan", response_model=list[AgentResponse])
async def scan_agents(config: Settings = Depends(get_config)) -> list[AgentResponse]:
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
