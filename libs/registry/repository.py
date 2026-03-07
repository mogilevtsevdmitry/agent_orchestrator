"""Agent repository for database operations."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import AgentModel
from libs.domain.schemas import AgentSchema


class AgentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert(self, agent: AgentSchema) -> AgentModel:
        """Insert or update agent by name."""
        result = await self.session.execute(select(AgentModel).where(AgentModel.name == agent.name))
        existing = result.scalar_one_or_none()

        if existing:
            existing.version = agent.version
            existing.description = agent.description
            existing.capabilities = agent.capabilities  # type: ignore[assignment]
            existing.model_profile = agent.model_profile.model_dump()  # type: ignore[assignment]
            existing.tool_grants = agent.tool_grants  # type: ignore[assignment]
            existing.policies = agent.policies  # type: ignore[assignment]
            existing.root_path = agent.root_path
            return existing

        model = AgentModel(
            id=agent.id,
            name=agent.name,
            description=agent.description,
            version=agent.version,
            capabilities=agent.capabilities,
            model_profile=agent.model_profile.model_dump(),
            tool_grants=agent.tool_grants,
            policies=agent.policies,
            root_path=agent.root_path,
        )
        self.session.add(model)
        return model

    async def get_by_name(self, name: str) -> AgentModel | None:
        result = await self.session.execute(select(AgentModel).where(AgentModel.name == name))
        return result.scalar_one_or_none()

    async def get_by_id(self, agent_id: str) -> AgentModel | None:
        result = await self.session.execute(select(AgentModel).where(AgentModel.id == agent_id))
        return result.scalar_one_or_none()

    async def list_all(self) -> list[AgentModel]:
        result = await self.session.execute(select(AgentModel).order_by(AgentModel.name))
        return list(result.scalars().all())

    async def find_by_capability(self, capability: str) -> list[AgentModel]:
        result = await self.session.execute(
            select(AgentModel).where(AgentModel.capabilities.contains([capability]))  # type: ignore[union-attr]
        )
        return list(result.scalars().all())
