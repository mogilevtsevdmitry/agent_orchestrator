"""Agent Registry Service — manages local agent definitions."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.schemas import AgentSchema
from libs.registry.loader import scan_agents_dir
from libs.registry.repository import AgentRepository


class AgentRegistryService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = AgentRepository(session)
        self.session = session

    async def scan_and_sync(self, agents_dir: Path) -> list[AgentSchema]:
        """Scan filesystem agents and sync to database."""
        agents = scan_agents_dir(agents_dir)
        for agent in agents:
            await self.repo.upsert(agent)
        await self.session.commit()
        return agents

    async def list_agents(self) -> list[AgentSchema]:
        models = await self.repo.list_all()
        return [self._to_schema(m) for m in models]

    async def get_agent(self, name: str) -> AgentSchema | None:
        model = await self.repo.get_by_name(name)
        return self._to_schema(model) if model else None

    async def get_agent_by_id(self, agent_id: str) -> AgentSchema | None:
        model = await self.repo.get_by_id(agent_id)
        return self._to_schema(model) if model else None

    async def find_by_capability(self, capability: str) -> list[AgentSchema]:
        models = await self.repo.find_by_capability(capability)
        return [self._to_schema(m) for m in models]

    @staticmethod
    def _to_schema(model: "AgentModel") -> AgentSchema:  # type: ignore[name-defined]  # noqa: F821
        from libs.domain.schemas import ModelProfile

        return AgentSchema(
            id=model.id,
            name=model.name,
            description=model.description,
            version=model.version,
            capabilities=model.capabilities,
            model_profile=ModelProfile(**model.model_profile),
            tool_grants=model.tool_grants,
            policies=model.policies,
            root_path=model.root_path,
            quality_score=model.quality_score,
            avg_cost=model.avg_cost,
            avg_latency=model.avg_latency,
            total_runs=model.total_runs,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
