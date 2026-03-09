"""Shared test configuration and fixtures."""

from __future__ import annotations

from typing import Any

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from apps.api.dependencies import get_db, get_run_dispatcher
from apps.api.main import app
from libs.domain.db.base import Base


# Track original column types for save/restore cycle
_original_types: dict[str, dict[str, Any]] = {}


def _save_and_patch_jsonb() -> None:
    """Save original JSONB types and replace with JSON for SQLite."""
    for table_name, table in Base.metadata.tables.items():
        if table_name not in _original_types:
            _original_types[table_name] = {}
        for column in table.columns:
            if isinstance(column.type, JSONB):
                _original_types[table_name][column.name] = column.type
                column.type = JSON()


def _restore_original_types() -> None:
    """Restore original JSONB types after tests."""
    for table_name, columns in _original_types.items():
        if table_name in Base.metadata.tables:
            table = Base.metadata.tables[table_name]
            for col_name, original_type in columns.items():
                if col_name in table.columns:
                    table.columns[col_name].type = original_type
    _original_types.clear()


@pytest_asyncio.fixture
async def db_session():
    """In-memory SQLite async session for unit tests.

    Patches JSONB → JSON for SQLite compatibility, then restores after.
    """
    _save_and_patch_jsonb()

    engine = create_async_engine("sqlite+aiosqlite://", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

    _restore_original_types()


@pytest_asyncio.fixture
async def api_client():
    """HTTP client with in-memory SQLite DB for API integration tests.

    Patches JSONB → JSON, sets up FastAPI dependency override, yields AsyncClient.
    """
    _save_and_patch_jsonb()

    engine = create_async_engine("sqlite+aiosqlite://", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_run_dispatcher] = lambda: (lambda _run_id: None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

    _restore_original_types()
