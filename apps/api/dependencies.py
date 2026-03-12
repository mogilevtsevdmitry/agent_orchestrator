"""FastAPI dependency injection."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from collections.abc import Callable

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.config import Settings, get_settings
from libs.domain.db.base import get_session_factory
from libs.domain.tenancy import TenantContext
from libs.runtime.llm_service import LLMService


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Database session dependency."""
    settings = get_settings()
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        yield session


def get_config() -> Settings:
    return get_settings()


def get_llm_service() -> LLMService:
    return LLMService(get_settings())


def get_run_dispatcher() -> Callable[[str], None]:
    """Dependency for background run dispatch."""
    from apps.worker.tasks.step_tasks import enqueue_run_execution

    return enqueue_run_execution


def get_tenant_context(request: Request) -> TenantContext | None:
    """Get tenant context attached by security middleware."""
    return getattr(request.state, "tenant_context", None)
