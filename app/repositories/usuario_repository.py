"""
app/repositories/usuario_repository.py

Acesso a dados de Usuário. `UsuarioRepositoryProtocol` é a abstração usada
pelo service (Dependency Inversion); `UsuarioRepository` é a implementação
real sobre SQLAlchemy async.
"""

from __future__ import annotations

import uuid
from typing import Optional, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import StatusIntegracaoLudos
from app.models.usuario import Usuario


class UsuarioRepositoryProtocol(Protocol):
    async def listar_pendentes_por_turma(self, turma_id: uuid.UUID) -> list[Usuario]: ...

    async def obter_por_login(self, login: str) -> Optional[Usuario]: ...

    async def salvar_todos(self, usuarios: list[Usuario]) -> None: ...


class UsuarioRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def listar_pendentes_por_turma(self, turma_id: uuid.UUID) -> list[Usuario]:
        # `turma` e `professor` são carregadas eagerly (selectinload) porque
        # o service lê `usuario.turma.codigo` e `usuario.professor.login`
        # durante a sincronização -- numa sessão async, um lazy-load
        # implícito ali levantaria MissingGreenlet.
        stmt = (
            select(Usuario)
            .options(selectinload(Usuario.turma), selectinload(Usuario.professor))
            .where(
                Usuario.turma_id == turma_id,
                Usuario.status_integracao == StatusIntegracaoLudos.PENDENTE,
            )
        )
        resultado = await self._session.execute(stmt)
        return list(resultado.scalars().all())

    async def obter_por_login(self, login: str) -> Optional[Usuario]:
        stmt = select(Usuario).where(Usuario.login == login)
        resultado = await self._session.execute(stmt)
        return resultado.scalar_one_or_none()

    async def salvar_todos(self, usuarios: list[Usuario]) -> None:
        self._session.add_all(usuarios)
        await self._session.commit()
