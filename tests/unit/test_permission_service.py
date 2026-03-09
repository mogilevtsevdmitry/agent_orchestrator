"""Unit tests for PermissionProfileService."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from libs.permissions.service import PermissionProfileService, _slugify


class TestSlugify:
    def test_simple(self):
        assert _slugify("Read Only Agent") == "read-only-agent"

    def test_special(self):
        assert _slugify("Full Access (v2)") == "full-access-v2"


class TestPermissionCreate:
    @pytest.mark.asyncio
    async def test_create_default(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        profile = await svc.create(name="Read Only")
        assert profile.id
        assert profile.name == "Read Only"
        assert profile.slug == "read-only"
        assert profile.file_read_scope == "workspace_only"
        assert profile.file_write_scope == "none"
        assert profile.network_access_mode == "denied"
        assert profile.shell_access is False
        assert profile.tool_access_mode == "none"
        assert profile.enabled is True

    @pytest.mark.asyncio
    async def test_create_full_access(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        profile = await svc.create(
            name="Full Access",
            file_read_scope="allowed_dirs",
            file_write_scope="allowed_dirs",
            allowed_directories_json=["/data", "/tmp"],
            network_access_mode="whitelist_only",
            allowed_domains_json=["api.openai.com", "api.anthropic.com"],
            shell_access=True,
            tool_access_mode="whitelist_only",
            allowed_tools_json=["python", "curl"],
            requires_approval_for_write=True,
            requires_approval_for_network=True,
        )
        assert profile.file_read_scope == "allowed_dirs"
        assert profile.file_write_scope == "allowed_dirs"
        assert profile.allowed_directories_json == ["/data", "/tmp"]
        assert profile.network_access_mode == "whitelist_only"
        assert profile.allowed_domains_json == ["api.openai.com", "api.anthropic.com"]
        assert profile.shell_access is True
        assert profile.tool_access_mode == "whitelist_only"
        assert profile.allowed_tools_json == ["python", "curl"]
        assert profile.requires_approval_for_write is True
        assert profile.requires_approval_for_network is True


class TestPermissionGet:
    @pytest.mark.asyncio
    async def test_get_existing(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        created = await svc.create(name="Get Me")
        found = await svc.get(created.id)
        assert found is not None
        assert found.name == "Get Me"

    @pytest.mark.asyncio
    async def test_get_nonexistent(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        assert await svc.get("no-id") is None

    @pytest.mark.asyncio
    async def test_get_by_slug(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        await svc.create(name="Slug Test")
        found = await svc.get_by_slug("slug-test")
        assert found is not None
        assert found.name == "Slug Test"


class TestPermissionList:
    @pytest.mark.asyncio
    async def test_list_empty(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        assert await svc.list_all() == []

    @pytest.mark.asyncio
    async def test_list_all(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        await svc.create(name="P1")
        await svc.create(name="P2")
        profiles = await svc.list_all()
        assert len(profiles) == 2

    @pytest.mark.asyncio
    async def test_list_enabled_only(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        await svc.create(name="Enabled", enabled=True)
        await svc.create(name="Disabled", enabled=False)
        profiles = await svc.list_all(enabled_only=True)
        assert len(profiles) == 1
        assert profiles[0].name == "Enabled"


class TestPermissionUpdate:
    @pytest.mark.asyncio
    async def test_update_name(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        p = await svc.create(name="Original")
        updated = await svc.update(p.id, name="Updated")
        assert updated is not None
        assert updated.name == "Updated"
        assert updated.slug == "updated"

    @pytest.mark.asyncio
    async def test_update_scopes(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        p = await svc.create(name="Test")
        updated = await svc.update(
            p.id,
            file_read_scope="allowed_dirs",
            file_write_scope="artifacts_only",
            network_access_mode="whitelist_only",
            shell_access=True,
        )
        assert updated is not None
        assert updated.file_read_scope == "allowed_dirs"
        assert updated.file_write_scope == "artifacts_only"
        assert updated.network_access_mode == "whitelist_only"
        assert updated.shell_access is True

    @pytest.mark.asyncio
    async def test_update_nonexistent(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        assert await svc.update("no-id", name="X") is None


class TestPermissionEnableDisable:
    @pytest.mark.asyncio
    async def test_enable(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        p = await svc.create(name="P", enabled=False)
        enabled = await svc.enable(p.id)
        assert enabled is not None
        assert enabled.enabled is True

    @pytest.mark.asyncio
    async def test_disable(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        p = await svc.create(name="P", enabled=True)
        disabled = await svc.disable(p.id)
        assert disabled is not None
        assert disabled.enabled is False

    @pytest.mark.asyncio
    async def test_enable_nonexistent(self, db_session: AsyncSession):
        svc = PermissionProfileService(db_session)
        assert await svc.enable("no-id") is None
