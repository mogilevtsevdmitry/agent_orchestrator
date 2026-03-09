"""Agent Registry Service — manages local agent definitions."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import AgentModel
from libs.domain.schemas import AgentSchema
from libs.registry.loader import scan_agents_dir
from libs.registry.repository import AgentRepository


def _slugify(name: str) -> str:
    s = name.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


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

    async def list_runtime_agents(
        self,
        *,
        enabled_only: bool = True,
        workspace_id: str | None = None,
        provider_id: str | None = None,
    ) -> list[AgentSchema]:
        models = await self.list_all(
            enabled_only=enabled_only,
            workspace_id=workspace_id,
            provider_id=provider_id,
        )
        return [self._to_schema(m) for m in models]

    # ── CRUD ──────────────────────────────────────────────

    async def create(self, **kwargs: object) -> AgentModel:
        name = str(kwargs.get("name", ""))
        if not name.strip():
            raise ValueError("Agent name is required")

        slug = _slugify(name)
        existing = await self._get_by_slug(slug)
        if existing:
            raise ValueError(f"Agent with name '{name}' already exists")

        model_name = str(kwargs.get("model_name", "") or "").strip() or "gpt-4o-mini"
        temperature = float(kwargs.get("temperature", 0.3))  # type: ignore[arg-type]
        max_tokens = int(kwargs.get("max_tokens", 4096))  # type: ignore[arg-type]
        profile_from_payload = kwargs.get("model_profile")
        if isinstance(profile_from_payload, dict):
            model_name = str(profile_from_payload.get("model_name", model_name) or model_name)
            temperature = float(profile_from_payload.get("temperature", temperature))
            max_tokens = int(profile_from_payload.get("max_tokens", max_tokens))

        model_profile = {
            "model_name": model_name,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        agent_id = str(uuid.uuid4())
        model = AgentModel(
            id=agent_id,
            name=name,
            slug=slug,
            description=str(kwargs.get("description", "")),
            version=str(kwargs.get("version", "0.0.1")),
            role=str(kwargs.get("role", "")),
            capabilities=kwargs.get("capabilities", []),
            model_profile=model_profile,
            tool_grants=kwargs.get("tool_grants", []),
            policies=kwargs.get("policies", {}),
            root_path=str(kwargs.get("root_path", "")),
            working_directory=str(kwargs.get("working_directory", "")),
            system_prompt=str(kwargs.get("system_prompt", "")),
            prompt_source=str(kwargs.get("prompt_source", "manual")),
            provider_id=kwargs.get("provider_id"),
            model_name=model_name,
            temperature=temperature,
            max_tokens=max_tokens,
            enabled=bool(kwargs.get("enabled", True)),
            tags_json=kwargs.get("tags_json", []),
            workspace_id=kwargs.get("workspace_id"),
            permission_profile_id=kwargs.get("permission_profile_id"),
        )
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        return model

    async def get(self, agent_id: str) -> AgentModel | None:
        result = await self.session.execute(
            select(AgentModel).where(AgentModel.id == agent_id)
        )
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> AgentModel | None:
        return await self._get_by_slug(slug)

    async def update(self, agent_id: str, **kwargs: object) -> AgentModel | None:
        model = await self.get(agent_id)
        if not model:
            return None

        for key, value in kwargs.items():
            if key == "name" and value:
                model.slug = _slugify(str(value))
            if hasattr(model, key):
                setattr(model, key, value)

        # Keep legacy JSON profile in sync with explicit model fields.
        profile_from_payload = kwargs.get("model_profile")
        if isinstance(profile_from_payload, dict):
            if "model_name" not in kwargs and "model_name" in profile_from_payload:
                model.model_name = str(profile_from_payload.get("model_name", model.model_name) or model.model_name)
            if "temperature" not in kwargs and "temperature" in profile_from_payload:
                model.temperature = float(profile_from_payload.get("temperature", model.temperature))
            if "max_tokens" not in kwargs and "max_tokens" in profile_from_payload:
                model.max_tokens = int(profile_from_payload.get("max_tokens", model.max_tokens))

        model.model_profile = {
            "model_name": model.model_name or "gpt-4o-mini",
            "temperature": float(model.temperature),
            "max_tokens": int(model.max_tokens),
        }

        await self.session.commit()
        await self.session.refresh(model)
        return model

    async def enable(self, agent_id: str) -> AgentModel | None:
        model = await self.get(agent_id)
        if not model:
            return None
        model.enabled = True
        await self.session.commit()
        await self.session.refresh(model)
        return model

    async def disable(self, agent_id: str) -> AgentModel | None:
        model = await self.get(agent_id)
        if not model:
            return None
        model.enabled = False
        await self.session.commit()
        await self.session.refresh(model)
        return model

    async def list_all(
        self,
        *,
        enabled_only: bool = False,
        workspace_id: str | None = None,
        provider_id: str | None = None,
    ) -> list[AgentModel]:
        stmt = select(AgentModel).order_by(AgentModel.name)
        if enabled_only:
            stmt = stmt.where(AgentModel.enabled.is_(True))
        if workspace_id:
            stmt = stmt.where(AgentModel.workspace_id == workspace_id)
        if provider_id:
            stmt = stmt.where(AgentModel.provider_id == provider_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def _get_by_slug(self, slug: str) -> AgentModel | None:
        result = await self.session.execute(
            select(AgentModel).where(AgentModel.slug == slug)
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _to_schema(model: AgentModel) -> AgentSchema:
        from libs.domain.schemas import ModelProfile

        raw_profile = model.model_profile or {}
        model_profile = ModelProfile(
            model_name=(model.model_name or raw_profile.get("model_name") or "gpt-4o-mini"),
            temperature=float(model.temperature if model.temperature is not None else raw_profile.get("temperature", 0.3)),
            max_tokens=int(model.max_tokens if model.max_tokens is not None else raw_profile.get("max_tokens", 4096)),
        )

        return AgentSchema(
            id=model.id,
            name=model.name,
            slug=getattr(model, "slug", None),
            description=model.description,
            version=model.version,
            role=getattr(model, "role", ""),
            capabilities=model.capabilities,
            model_profile=model_profile,
            tool_grants=model.tool_grants,
            policies=model.policies,
            root_path=model.root_path,
            working_directory=getattr(model, "working_directory", ""),
            system_prompt=getattr(model, "system_prompt", ""),
            prompt_source=getattr(model, "prompt_source", "file"),
            provider_id=getattr(model, "provider_id", None),
            model_name=model_profile.model_name,
            temperature=model_profile.temperature,
            max_tokens=model_profile.max_tokens,
            enabled=getattr(model, "enabled", True),
            tags_json=getattr(model, "tags_json", []),
            quality_score=model.quality_score,
            avg_cost=model.avg_cost,
            avg_latency=model.avg_latency,
            total_runs=model.total_runs,
            workspace_id=model.workspace_id,
            permission_profile_id=model.permission_profile_id,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
