"""Unit tests for Agent CRUD in AgentRegistryService."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from libs.registry.service import AgentRegistryService, _slugify


class TestSlugify:
    def test_basic(self) -> None:
        assert _slugify("Hello World") == "hello-world"

    def test_special_chars(self) -> None:
        assert _slugify("My Agent (v2)") == "my-agent-v2"

    def test_leading_trailing(self) -> None:
        assert _slugify("  --test--  ") == "test"


class TestCreateAgent:
    @pytest.mark.asyncio
    async def test_create(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        agent = await svc.create(name="Code Writer", description="Writes code")
        assert agent.name == "Code Writer"
        assert agent.slug == "code-writer"
        assert agent.enabled is True
        assert agent.id

    @pytest.mark.asyncio
    async def test_create_with_all_fields(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        agent = await svc.create(
            name="Full Agent",
            description="Full featured",
            role="developer",
            system_prompt="You are an agent.",
            provider_id="prov-1",
            model_name="gpt-4o",
            temperature=0.7,
            max_tokens=8192,
            tags_json=["ai", "code"],
        )
        assert agent.role == "developer"
        assert agent.system_prompt == "You are an agent."
        assert agent.provider_id == "prov-1"
        assert agent.model_name == "gpt-4o"
        assert agent.temperature == 0.7
        assert agent.max_tokens == 8192
        assert agent.model_profile["model_name"] == "gpt-4o"
        assert agent.model_profile["temperature"] == 0.7
        assert agent.model_profile["max_tokens"] == 8192

    @pytest.mark.asyncio
    async def test_create_duplicate(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        await svc.create(name="Dup")
        with pytest.raises(ValueError, match="already exists"):
            await svc.create(name="Dup")

    @pytest.mark.asyncio
    async def test_create_empty_name(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        with pytest.raises(ValueError, match="required"):
            await svc.create(name="")


class TestGetAgent:
    @pytest.mark.asyncio
    async def test_get(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        created = await svc.create(name="Agent1")
        found = await svc.get(created.id)
        assert found is not None
        assert found.name == "Agent1"

    @pytest.mark.asyncio
    async def test_get_not_found(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        assert await svc.get("nonexistent") is None


class TestUpdateAgent:
    @pytest.mark.asyncio
    async def test_update(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        created = await svc.create(name="Original")
        updated = await svc.update(created.id, name="Updated", description="New desc")
        assert updated is not None
        assert updated.name == "Updated"
        assert updated.slug == "updated"
        assert updated.description == "New desc"

    @pytest.mark.asyncio
    async def test_update_not_found(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        result = await svc.update("nope", name="X")
        assert result is None

    @pytest.mark.asyncio
    async def test_update_syncs_model_profile(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        created = await svc.create(name="Runtime Config")
        updated = await svc.update(created.id, model_name="claude-3-5-sonnet", temperature=0.2, max_tokens=2048)
        assert updated is not None
        assert updated.model_profile["model_name"] == "claude-3-5-sonnet"
        assert updated.model_profile["temperature"] == 0.2
        assert updated.model_profile["max_tokens"] == 2048


class TestEnableDisable:
    @pytest.mark.asyncio
    async def test_enable(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        agent = await svc.create(name="A", enabled=False)
        assert agent.enabled is False
        result = await svc.enable(agent.id)
        assert result is not None
        assert result.enabled is True

    @pytest.mark.asyncio
    async def test_disable(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        agent = await svc.create(name="A")
        result = await svc.disable(agent.id)
        assert result is not None
        assert result.enabled is False


class TestListAll:
    @pytest.mark.asyncio
    async def test_list_all(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        await svc.create(name="A1")
        await svc.create(name="A2")
        all_agents = await svc.list_all()
        assert len(all_agents) == 2

    @pytest.mark.asyncio
    async def test_list_enabled_only(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        await svc.create(name="Active", enabled=True)
        await svc.create(name="Inactive", enabled=False)
        agents = await svc.list_all(enabled_only=True)
        assert len(agents) == 1
        assert agents[0].name == "Active"

    @pytest.mark.asyncio
    async def test_list_by_workspace(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        await svc.create(name="W1 Agent", workspace_id="ws-1")
        await svc.create(name="W2 Agent", workspace_id="ws-2")
        agents = await svc.list_all(workspace_id="ws-1")
        assert len(agents) == 1
        assert agents[0].name == "W1 Agent"

    @pytest.mark.asyncio
    async def test_list_by_provider(self, db_session: AsyncSession) -> None:
        svc = AgentRegistryService(db_session)
        await svc.create(name="P1 Agent", provider_id="prov-1")
        await svc.create(name="P2 Agent", provider_id="prov-2")
        agents = await svc.list_all(provider_id="prov-1")
        assert len(agents) == 1
        assert agents[0].name == "P1 Agent"
