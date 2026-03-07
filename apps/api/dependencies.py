"""FastAPI dependency injection."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from libs.domain.config import Settings, get_settings
from libs.domain.db.base import get_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Database session dependency."""
    settings = get_settings()
    factory = get_session_factory(settings.database_url)
    async with factory() as session:
        yield session


def get_config() -> Settings:
    return get_settings()
