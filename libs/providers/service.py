"""Provider registry service."""

from __future__ import annotations

import os
import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.db.models import ProviderModel, ProviderModelModel
from libs.domain.enums import HealthStatus


def _slugify(text: str) -> str:
    """Convert text to URL-friendly slug."""
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-")


class ProviderService:
    """Service for provider CRUD, health checks, and model management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── CRUD ────────────────────────────────────────

    async def create(
        self,
        name: str,
        type: str,
        *,
        base_url: str = "",
        auth_mode: str = "api_key",
        api_key: str = "",
        api_key_ref: str = "",
        default_model_name: str = "",
        enabled: bool = True,
        is_default: bool = False,
    ) -> ProviderModel:
        """Create a new provider."""
        provider = ProviderModel(
            id=str(uuid.uuid4()),
            name=name,
            slug=_slugify(name),
            type=type,
            base_url=base_url,
            auth_mode=auth_mode,
            api_key=api_key,
            api_key_ref=api_key_ref,
            enabled=enabled,
            is_default=is_default,
            health_status=HealthStatus.UNKNOWN,
        )
        if is_default:
            await self._clear_default()
        self.session.add(provider)
        await self.session.commit()
        if default_model_name.strip():
            await self.upsert_default_model(provider.id, default_model_name)
        await self.session.refresh(provider)
        return provider

    async def get(self, provider_id: str) -> ProviderModel | None:
        """Get provider by ID."""
        result = await self.session.execute(
            select(ProviderModel).where(ProviderModel.id == provider_id)
        )
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> ProviderModel | None:
        """Get provider by slug."""
        result = await self.session.execute(
            select(ProviderModel).where(ProviderModel.slug == slug)
        )
        return result.scalar_one_or_none()

    async def list_all(self, *, enabled_only: bool = False) -> list[ProviderModel]:
        """List all providers."""
        stmt = select(ProviderModel).order_by(ProviderModel.created_at.desc())
        if enabled_only:
            stmt = stmt.where(ProviderModel.enabled == True)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update(
        self,
        provider_id: str,
        **kwargs: str | bool | None,
    ) -> ProviderModel | None:
        """Update provider fields."""
        provider = await self.get(provider_id)
        if not provider:
            return None

        allowed_fields = {
            "name", "type", "base_url", "auth_mode", "api_key", "api_key_ref",
        }
        default_model_name = kwargs.pop("default_model_name", None)
        for key, value in kwargs.items():
            if key in allowed_fields and value is not None:
                setattr(provider, key, value)
        if "name" in kwargs and kwargs["name"] is not None:
            provider.slug = _slugify(str(kwargs["name"]))

        await self.session.commit()
        if isinstance(default_model_name, str) and default_model_name.strip():
            await self.upsert_default_model(provider_id, default_model_name)
        await self.session.refresh(provider)
        return provider

    async def enable(self, provider_id: str) -> ProviderModel | None:
        """Enable a provider."""
        provider = await self.get(provider_id)
        if not provider:
            return None
        provider.enabled = True
        await self.session.commit()
        await self.session.refresh(provider)
        return provider

    async def disable(self, provider_id: str) -> ProviderModel | None:
        """Disable a provider."""
        provider = await self.get(provider_id)
        if not provider:
            return None
        provider.enabled = False
        await self.session.commit()
        await self.session.refresh(provider)
        return provider

    async def delete(self, provider_id: str) -> bool:
        """Delete provider and related provider models."""
        provider = await self.get(provider_id)
        if not provider:
            return False

        await self.session.execute(
            delete(ProviderModelModel).where(ProviderModelModel.provider_id == provider_id)
        )
        await self.session.delete(provider)
        await self.session.commit()
        return True

    async def set_default(self, provider_id: str) -> ProviderModel | None:
        """Set provider as default, clearing previous default."""
        provider = await self.get(provider_id)
        if not provider:
            return None
        await self._clear_default()
        provider.is_default = True
        await self.session.commit()
        await self.session.refresh(provider)
        return provider

    # ── Health Check ────────────────────────────────

    async def test_connection(self, provider_id: str) -> dict:
        """Test provider connection. Returns {ok, error?, latency_ms}."""
        provider = await self.get(provider_id)
        if not provider:
            return {"ok": False, "error": "Provider not found", "latency_ms": 0}

        start = datetime.now(UTC)
        try:
            # Prefer key stored in DB; keep env var support as fallback.
            api_key = self._resolve_provider_api_key(provider)

            if provider.auth_mode == "api_key" and not api_key and provider.type != "claude_cli":
                source_hint = "provider settings"
                if provider.api_key_ref:
                    source_hint = f"provider settings or env var: {provider.api_key_ref}"
                raise ValueError(
                    f"API key not configured in {source_hint}"
                )

            # Claude CLI provider: test via subprocess ping
            if provider.type == "claude_cli":
                from libs.runtime.claude_cli_service import complete_via_cli
                from libs.runtime.llm_models import LLMMessage
                test_model = await self._resolve_test_model(provider)
                await complete_via_cli(
                    messages=[LLMMessage(role="user", content="Say OK")],
                    model=test_model,
                    max_tokens=5,
                )
            else:
                # Try to import and call litellm for a minimal completion
                import litellm

                completion_config = await self.build_completion_config(provider_id=provider.id)

                kwargs: dict = {
                    **completion_config,
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 5,
                    "drop_params": True,
                }

                try:
                    await litellm.acompletion(**kwargs)
                except Exception as exc:
                    # Work around LiteLLM/OpenRouter param compatibility issues.
                    if provider.type == "openrouter" and "unexpected keyword argument 'usage'" in str(exc):
                        await self._test_openrouter_models_endpoint(provider, api_key)
                    else:
                        raise

            elapsed = int((datetime.now(UTC) - start).total_seconds() * 1000)
            provider.health_status = HealthStatus.HEALTHY
            provider.last_health_check_at = datetime.now(UTC)
            provider.last_health_error = None
            await self.session.commit()
            return {"ok": True, "latency_ms": elapsed}

        except Exception as exc:
            elapsed = int((datetime.now(UTC) - start).total_seconds() * 1000)
            error_msg = str(exc)
            provider.health_status = HealthStatus.UNHEALTHY
            provider.last_health_check_at = datetime.now(UTC)
            provider.last_health_error = error_msg
            await self.session.commit()
            return {"ok": False, "error": error_msg, "latency_ms": elapsed}

    # ── Models ──────────────────────────────────────

    async def list_models(self, provider_id: str) -> list[ProviderModelModel]:
        """List models for a provider."""
        result = await self.session.execute(
            select(ProviderModelModel)
            .where(ProviderModelModel.provider_id == provider_id)
            .order_by(ProviderModelModel.model_name)
        )
        return list(result.scalars().all())

    async def get_default_model_name(self, provider_id: str) -> str:
        models = await self.list_models(provider_id)
        default_model = next((model for model in models if model.is_default), None)
        if default_model is not None:
            return default_model.model_name
        enabled_model = next((model for model in models if model.enabled), None)
        if enabled_model is not None:
            return enabled_model.model_name
        return ""

    async def sync_models(
        self,
        provider_id: str,
        models: list[dict],
    ) -> list[ProviderModelModel]:
        """Sync models for a provider — replaces existing models with new list.

        Each dict in models should have: model_name, display_name?, enabled?, is_default?
        """
        provider = await self.get(provider_id)
        if not provider:
            return []

        # Delete existing models for this provider
        existing = await self.list_models(provider_id)
        for m in existing:
            await self.session.delete(m)
        await self.session.flush()

        # Create new models
        created: list[ProviderModelModel] = []
        for model_data in models:
            model = ProviderModelModel(
                id=str(uuid.uuid4()),
                provider_id=provider_id,
                model_name=model_data["model_name"],
                display_name=model_data.get("display_name", ""),
                enabled=model_data.get("enabled", True),
                is_default=model_data.get("is_default", False),
                metadata_json=model_data.get("metadata_json", {}),
            )
            self.session.add(model)
            created.append(model)

        await self.session.commit()
        # Refresh all created models
        for m in created:
            await self.session.refresh(m)
        return created

    async def upsert_default_model(self, provider_id: str, model_name: str) -> ProviderModelModel | None:
        normalized_name = str(model_name or "").strip()
        if not normalized_name:
            return None

        provider = await self.get(provider_id)
        if not provider:
            return None

        existing_models = await self.list_models(provider_id)
        target_model: ProviderModelModel | None = None
        for model in existing_models:
            model.is_default = False
            if model.model_name == normalized_name:
                target_model = model

        if target_model is None:
            target_model = ProviderModelModel(
                id=str(uuid.uuid4()),
                provider_id=provider_id,
                model_name=normalized_name,
                display_name=normalized_name,
                enabled=True,
                is_default=True,
                metadata_json={},
            )
            self.session.add(target_model)
        else:
            target_model.enabled = True
            target_model.is_default = True
            if not (target_model.display_name or "").strip():
                target_model.display_name = normalized_name

        await self.session.commit()
        await self.session.refresh(target_model)
        return target_model

    async def build_completion_config(
        self,
        *,
        provider_id: str,
        requested_model_name: str | None = None,
    ) -> dict[str, object]:
        provider = await self.get(provider_id)
        if not provider:
            raise ValueError("Provider not found")

        resolved_model_name = await self._resolve_runtime_model(provider=provider, requested_model_name=requested_model_name)
        config: dict[str, object] = {"model": resolved_model_name}

        # Claude CLI provider: bypass litellm entirely
        if provider.type == "claude_cli":
            config["_claude_cli"] = True
            return config

        api_key = self._resolve_provider_api_key(provider)
        if api_key:
            config["api_key"] = api_key
        native_providers = ("anthropic", "openai")
        if provider.base_url and provider.type not in native_providers:
            config["api_base"] = provider.base_url
        if provider.type == "custom":
            config["custom_llm_provider"] = "openai"
        return config

    # ── Private ─────────────────────────────────────

    async def _clear_default(self) -> None:
        """Clear is_default flag from all providers."""
        await self.session.execute(
            update(ProviderModel)
            .where(ProviderModel.is_default == True)
            .values(is_default=False)
        )

    @staticmethod
    def _resolve_provider_api_key(provider: ProviderModel) -> str:
        """Resolve API key from DB first, then from env by reference."""
        db_key = (provider.api_key or "").strip()
        if db_key:
            return db_key
        if provider.api_key_ref:
            return os.environ.get(provider.api_key_ref, "")
        return ""

    async def _resolve_test_model(self, provider: ProviderModel) -> str:
        default_model_name = await self.get_default_model_name(provider.id)
        if default_model_name:
            return self._normalize_runtime_model_name(provider=provider, model_name=default_model_name)

        fallback_models = {
            "openai": "gpt-4o-mini",
            "anthropic": "claude-3-5-haiku-latest",
            "claude_cli": "sonnet",
            "ollama": "llama3.1",
        }
        fallback_model = fallback_models.get(provider.type)
        if fallback_model:
            return self._normalize_runtime_model_name(provider=provider, model_name=fallback_model)

        raise ValueError(
            "Default model is not configured for this provider. "
            "Set a default model before testing the connection."
        )

    async def _resolve_runtime_model(self, *, provider: ProviderModel, requested_model_name: str | None) -> str:
        candidate = str(requested_model_name or "").strip()
        if not candidate:
            candidate = await self._resolve_test_model(provider)
        return self._normalize_runtime_model_name(provider=provider, model_name=candidate)

    @staticmethod
    def _normalize_runtime_model_name(*, provider: ProviderModel, model_name: str) -> str:
        normalized_name = str(model_name or "").strip()
        if not normalized_name:
            return normalized_name
        known_prefixes = (
            "openai/",
            "anthropic/",
            "openrouter/",
            "ollama/",
            "claude-cli/",
            "gemini/",
            "bedrock/",
            "azure/",
            "vertex_ai/",
            "huggingface/",
            "mistral/",
            "groq/",
            "cohere/",
            "deepseek/",
        )
        if normalized_name.startswith(known_prefixes):
            return normalized_name
        if provider.type == "custom" and "/" in normalized_name:
            return normalized_name.split("/", 1)[1].strip() or normalized_name
        if provider.type == "openrouter":
            return f"openrouter/{normalized_name}"
        if provider.type == "ollama":
            return f"ollama/{normalized_name}"
        if provider.type == "claude_cli":
            return f"claude-cli/{normalized_name}"
        return normalized_name

    @staticmethod
    async def _test_openrouter_models_endpoint(provider: ProviderModel, api_key: str) -> None:
        """Fallback healthcheck for OpenRouter when chat completion call fails on params."""
        import httpx

        api_base = (provider.base_url or "https://openrouter.ai/api/v1").rstrip("/")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(f"{api_base}/models", headers=headers)
            response.raise_for_status()
