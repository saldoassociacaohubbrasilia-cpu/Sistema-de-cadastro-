"""
app/db/session.py

Engine e sessão assíncronos (PostgreSQL via asyncpg). Tudo é construído sob
demanda (`lru_cache`), não no import do módulo, para que importar este
arquivo não exija DATABASE_URL definida (ex.: em testes que não usam banco).
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    return create_async_engine(settings.database_url, echo=settings.sql_echo, pool_pre_ping=True)


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency do FastAPI: uma sessão por requisição."""
    async with get_session_factory()() as session:
        yield session
