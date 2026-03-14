"""Unit tests for ProviderService."""

from __future__ import annotations

import sys
import types

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.enums import HealthStatus
from libs.providers.service import ProviderService, _slugify

# ── Slugify ─────────────────────────────────────────


class TestSlugify:
    def test_simple(self):
        assert _slugify("OpenAI") == "openai"

    def test_spaces(self):
        assert _slugify("My Provider") == "my-provider"

    def test_special_chars(self):
        assert _slugify("Open Router (v2)") == "open-router-v2"

    def test_multiple_spaces(self):
        assert _slugify("  A   B  ") == "a-b"

    def test_unicode(self):
        assert _slugify("Провайдер Один") == "провайдер-один"


# ── Create ──────────────────────────────────────────


class TestProviderCreate:
    @pytest.mark.asyncio
    async def test_create_provider(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        provider = await svc.create(
            name="OpenAI",
            type="openai",
            api_key="db-secret",
            api_key_ref="OPENAI_API_KEY",
        )
        assert provider.id
        assert provider.name == "OpenAI"
        assert provider.slug == "openai"
        assert provider.type == "openai"
        assert provider.auth_mode == "api_key"
        assert provider.api_key == "db-secret"
        assert provider.api_key_ref == "OPENAI_API_KEY"
        assert provider.enabled is True
        assert provider.is_default is False
        assert provider.health_status == HealthStatus.UNKNOWN

    @pytest.mark.asyncio
    async def test_create_default_provider(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p1 = await svc.create(name="P1", type="openai", is_default=True)
        assert p1.is_default is True

        p2 = await svc.create(name="P2", type="anthropic", is_default=True)
        assert p2.is_default is True

        # p1 should no longer be default
        refreshed = await svc.get(p1.id)
        assert refreshed is not None
        assert refreshed.is_default is False

    @pytest.mark.asyncio
    async def test_create_with_all_fields(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        provider = await svc.create(
            name="Custom Provider",
            type="custom",
            base_url="https://api.custom.com/v1",
            auth_mode="none",
            api_key_ref="",
            enabled=False,
        )
        assert provider.type == "custom"
        assert provider.base_url == "https://api.custom.com/v1"
        assert provider.auth_mode == "none"
        assert provider.enabled is False

    @pytest.mark.asyncio
    async def test_create_provider_with_default_model(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        provider = await svc.create(
            name="OpenAI",
            type="openai",
            default_model_name="gpt-4o-mini",
        )

        default_model_name = await svc.get_default_model_name(provider.id)
        models = await svc.list_models(provider.id)

        assert default_model_name == "gpt-4o-mini"
        assert len(models) == 1
        assert models[0].is_default is True
        assert models[0].enabled is True


# ── Get ─────────────────────────────────────────────


class TestProviderGet:
    @pytest.mark.asyncio
    async def test_get_existing(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        created = await svc.create(name="Get Me", type="openai")
        found = await svc.get(created.id)
        assert found is not None
        assert found.name == "Get Me"

    @pytest.mark.asyncio
    async def test_get_nonexistent(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        assert await svc.get("no-such-id") is None

    @pytest.mark.asyncio
    async def test_get_by_slug(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        await svc.create(name="Slug Test", type="openai")
        found = await svc.get_by_slug("slug-test")
        assert found is not None
        assert found.name == "Slug Test"


# ── List ────────────────────────────────────────────


class TestProviderList:
    @pytest.mark.asyncio
    async def test_list_empty(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        providers = await svc.list_all()
        assert providers == []

    @pytest.mark.asyncio
    async def test_list_all(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        await svc.create(name="P1", type="openai")
        await svc.create(name="P2", type="anthropic")
        providers = await svc.list_all()
        assert len(providers) == 2

    @pytest.mark.asyncio
    async def test_list_enabled_only(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        await svc.create(name="Enabled", type="openai", enabled=True)
        await svc.create(name="Disabled", type="openai", enabled=False)
        providers = await svc.list_all(enabled_only=True)
        assert len(providers) == 1
        assert providers[0].name == "Enabled"


# ── Update ──────────────────────────────────────────


class TestProviderUpdate:
    @pytest.mark.asyncio
    async def test_update_name(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="Original", type="openai")
        updated = await svc.update(p.id, name="Updated")
        assert updated is not None
        assert updated.name == "Updated"
        assert updated.slug == "updated"

    @pytest.mark.asyncio
    async def test_update_nonexistent(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        result = await svc.update("no-such-id", name="X")
        assert result is None

    @pytest.mark.asyncio
    async def test_update_multiple_fields(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="Multi", type="openai")
        updated = await svc.update(
            p.id,
            name="Multi Updated",
            base_url="https://new.api.com",
            api_key="updated-secret",
            api_key_ref="NEW_KEY",
        )
        assert updated is not None
        assert updated.name == "Multi Updated"
        assert updated.base_url == "https://new.api.com"
        assert updated.api_key == "updated-secret"
        assert updated.api_key_ref == "NEW_KEY"

    @pytest.mark.asyncio
    async def test_update_upserts_default_model(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="Custom", type="custom")

        updated = await svc.update(p.id, default_model_name="wormsoft/gpt-5.2")
        default_model_name = await svc.get_default_model_name(p.id)

        assert updated is not None
        assert default_model_name == "wormsoft/gpt-5.2"


# ── Enable / Disable ───────────────────────────────


class TestProviderEnableDisable:
    @pytest.mark.asyncio
    async def test_enable(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="P", type="openai", enabled=False)
        assert p.enabled is False
        enabled = await svc.enable(p.id)
        assert enabled is not None
        assert enabled.enabled is True

    @pytest.mark.asyncio
    async def test_disable(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="P", type="openai", enabled=True)
        disabled = await svc.disable(p.id)
        assert disabled is not None
        assert disabled.enabled is False

    @pytest.mark.asyncio
    async def test_enable_nonexistent(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        assert await svc.enable("no-id") is None

    @pytest.mark.asyncio
    async def test_disable_nonexistent(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        assert await svc.disable("no-id") is None


# ── Delete ──────────────────────────────────────────


class TestProviderDelete:
    @pytest.mark.asyncio
    async def test_delete_existing_provider(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="To Delete", type="openai")

        deleted = await svc.delete(p.id)
        assert deleted is True
        assert await svc.get(p.id) is None

    @pytest.mark.asyncio
    async def test_delete_nonexistent_provider(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        deleted = await svc.delete("no-id")
        assert deleted is False

    @pytest.mark.asyncio
    async def test_delete_removes_related_models(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="With Models", type="openai")
        await svc.sync_models(p.id, [
            {"model_name": "gpt-4o"},
            {"model_name": "gpt-4o-mini"},
        ])
        models_before = await svc.list_models(p.id)
        assert len(models_before) == 2

        deleted = await svc.delete(p.id)
        assert deleted is True

        models_after = await svc.list_models(p.id)
        assert models_after == []


# ── Set Default ─────────────────────────────────────


class TestProviderSetDefault:
    @pytest.mark.asyncio
    async def test_set_default(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p1 = await svc.create(name="P1", type="openai", is_default=True)
        p2 = await svc.create(name="P2", type="anthropic")

        result = await svc.set_default(p2.id)
        assert result is not None
        assert result.is_default is True

        refreshed = await svc.get(p1.id)
        assert refreshed is not None
        assert refreshed.is_default is False

    @pytest.mark.asyncio
    async def test_set_default_nonexistent(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        assert await svc.set_default("no-id") is None


# ── Models ──────────────────────────────────────────


class TestProviderModels:
    @pytest.mark.asyncio
    async def test_list_models_empty(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="P", type="openai")
        models = await svc.list_models(p.id)
        assert models == []

    @pytest.mark.asyncio
    async def test_sync_models(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="P", type="openai")
        models = await svc.sync_models(p.id, [
            {"model_name": "gpt-4o", "display_name": "GPT-4o"},
            {"model_name": "gpt-4o-mini", "display_name": "GPT-4o Mini", "is_default": True},
        ])
        assert len(models) == 2
        assert models[0].model_name == "gpt-4o"
        assert models[1].model_name == "gpt-4o-mini"
        assert models[1].is_default is True

    @pytest.mark.asyncio
    async def test_sync_models_replaces(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(name="P", type="openai")

        # First sync
        await svc.sync_models(p.id, [
            {"model_name": "old-model"},
        ])
        models = await svc.list_models(p.id)
        assert len(models) == 1

        # Second sync replaces
        await svc.sync_models(p.id, [
            {"model_name": "new-model-1"},
            {"model_name": "new-model-2"},
        ])
        models = await svc.list_models(p.id)
        assert len(models) == 2
        names = {m.model_name for m in models}
        assert names == {"new-model-1", "new-model-2"}

    @pytest.mark.asyncio
    async def test_sync_models_nonexistent_provider(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        result = await svc.sync_models("no-id", [{"model_name": "test"}])
        assert result == []


# ── Test Connection ─────────────────────────────────


class TestProviderTestConnection:
    @pytest.mark.asyncio
    async def test_connection_nonexistent(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        result = await svc.test_connection("no-id")
        assert result["ok"] is False
        assert "not found" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_connection_missing_api_key(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(
            name="No Key",
            type="openai",
            api_key_ref="NONEXISTENT_ENV_VAR_12345",
        )
        result = await svc.test_connection(p.id)
        assert result["ok"] is False
        assert "api key" in result["error"].lower() or "not found" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_connection_uses_db_api_key(self, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
        svc = ProviderService(db_session)
        p = await svc.create(
            name="DB Key",
            type="openai",
            api_key="db-secret",
            api_key_ref="NONEXISTENT_ENV_VAR_12345",
        )

        called_kwargs: dict = {}

        async def fake_acompletion(**kwargs):
            called_kwargs.update(kwargs)
            return {"id": "fake"}

        fake_litellm = types.SimpleNamespace(acompletion=fake_acompletion)
        monkeypatch.setitem(sys.modules, "litellm", fake_litellm)

        result = await svc.test_connection(p.id)
        assert result["ok"] is True
        assert called_kwargs["api_key"] == "db-secret"
        assert called_kwargs["drop_params"] is True
        assert called_kwargs["model"] == "gpt-4o-mini"

    @pytest.mark.asyncio
    async def test_connection_uses_default_model_when_configured(self, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
        svc = ProviderService(db_session)
        p = await svc.create(
            name="Custom API",
            type="custom",
            api_key="db-secret",
            default_model_name="wormsoft/gpt-5.2",
        )

        called_kwargs: dict = {}

        async def fake_acompletion(**kwargs):
            called_kwargs.update(kwargs)
            return {"id": "fake"}

        fake_litellm = types.SimpleNamespace(acompletion=fake_acompletion)
        monkeypatch.setitem(sys.modules, "litellm", fake_litellm)

        result = await svc.test_connection(p.id)

        assert result["ok"] is True
        assert called_kwargs["model"] == "gpt-5.2"
        assert called_kwargs["custom_llm_provider"] == "openai"

    @pytest.mark.asyncio
    async def test_connection_requires_default_model_for_custom_provider(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(
            name="Custom API",
            type="custom",
            api_key="db-secret",
        )

        result = await svc.test_connection(p.id)

        assert result["ok"] is False
        assert "default model" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_connection_openrouter_usage_param_fallback(
        self,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ):
        svc = ProviderService(db_session)
        p = await svc.create(
            name="OpenRouter Fallback",
            type="openrouter",
            base_url="https://openrouter.ai/api/v1",
            api_key="db-secret",
            default_model_name="openai/gpt-4o-mini",
        )

        async def fail_acompletion(**_kwargs):
            raise Exception("AsyncCompletions.create() got an unexpected keyword argument 'usage'")

        fake_litellm = types.SimpleNamespace(acompletion=fail_acompletion)
        monkeypatch.setitem(sys.modules, "litellm", fake_litellm)

        called: dict[str, bool] = {"ok": False}

        async def fake_fallback(_provider, _api_key):
            called["ok"] = True

        monkeypatch.setattr(
            ProviderService,
            "_test_openrouter_models_endpoint",
            staticmethod(fake_fallback),
        )

        result = await svc.test_connection(p.id)
        assert result["ok"] is True
        assert called["ok"] is True

    @pytest.mark.asyncio
    async def test_build_completion_config_for_custom_provider_uses_provider_credentials(self, db_session: AsyncSession):
        svc = ProviderService(db_session)
        p = await svc.create(
            name="Custom API",
            type="custom",
            base_url="https://ai.wormsoft.ru/api/gpt",
            api_key="db-secret",
            default_model_name="wormsoft/gpt-5.2",
        )

        config = await svc.build_completion_config(provider_id=p.id, requested_model_name="wormsoft/gpt-5.2")

        assert config["model"] == "gpt-5.2"
        assert config["api_key"] == "db-secret"
        assert config["api_base"] == "https://ai.wormsoft.ru/api/gpt"
        assert config["custom_llm_provider"] == "openai"
