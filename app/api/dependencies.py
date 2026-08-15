"""
app/api/dependencies.py

Fábricas de dependência do FastAPI. Nenhuma delas guarda estado global de
propósito -- a sessão de banco e o client HTTP da Ludos vivem só durante a
requisição.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.integrations.ludos.client import LudosAPIClient
from app.repositories.log_integracao_repository import LogIntegracaoRepository
from app.repositories.usuario_repository import UsuarioRepository
from app.services.usuario_integracao_service import UsuarioIntegracaoService


async def get_ludos_client(
    settings: Settings = Depends(get_settings),
) -> AsyncGenerator[LudosAPIClient, None]:
    async with LudosAPIClient(settings) as client:
        yield client


def get_usuario_integracao_service(
    session: AsyncSession = Depends(get_session),
    ludos_client: LudosAPIClient = Depends(get_ludos_client),
) -> UsuarioIntegracaoService:
    return UsuarioIntegracaoService(
        ludos_client=ludos_client,
        usuario_repo=UsuarioRepository(session),
        log_repo=LogIntegracaoRepository(session),
    )
