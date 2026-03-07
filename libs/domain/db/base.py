"""Database engine and session configuration."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from libs.domain.config import get_settings


class Base(DeclarativeBase):
    pass


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_engine(database_url: str | None = None) -> AsyncEngine:
    """Initialize the global engine and session factory."""
    global _engine, _session_factory  # noqa: PLW0603
    url = database_url or get_settings().database_url
    _engine = create_async_engine(url, echo=False, pool_pre_ping=True)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_engine(database_url: str | None = None) -> AsyncEngine:
    global _engine  # noqa: PLW0603
    if _engine is None:
        return init_engine(database_url)
    return _engine


def async_session_factory() -> async_sessionmaker[AsyncSession]:
    """Get the global session factory, initializing if needed."""
    global _session_factory  # noqa: PLW0603
    if _session_factory is None:
        init_engine()
    assert _session_factory is not None
    return _session_factory


def get_session_factory(database_url: str | None = None) -> async_sessionmaker[AsyncSession]:
    engine = get_engine(database_url)
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(database_url: str | None = None) -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory(database_url)
    async with factory() as session:
        yield session
