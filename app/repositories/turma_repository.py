"""
app/repositories/turma_repository.py

Acesso a dados de Turma. `obter_ou_criar` é idempotente por `codigo` -- a
mesma turma aparece em várias linhas da planilha, e o script pode ser
rodado mais de uma vez sobre o mesmo arquivo.
"""

from __future__ import annotations

import uuid
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import ContextoInstitucional
from app.models.turma import Turma


class TurmaRepositoryProtocol(Protocol):
    async def obter_ou_criar(
        self, *, codigo: str, nome: str, contexto: ContextoInstitucional, professor_id: uuid.UUID
    ) -> Turma: ...


class TurmaRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def obter_ou_criar(
        self, *, codigo: str, nome: str, contexto: ContextoInstitucional, professor_id: uuid.UUID
    ) -> Turma:
        stmt = select(Turma).where(Turma.codigo == codigo)
        resultado = await self._session.execute(stmt)
        turma = resultado.scalar_one_or_none()
        if turma is not None:
            return turma

        turma = Turma(codigo=codigo, nome=nome, contexto=contexto, professor_id=professor_id)
        self._session.add(turma)
        await self._session.flush()
        return turma
