"""
app/repositories/professor_repository.py

Acesso a dados de Professor. `obter_ou_criar` é idempotente por `login` --
necessário para a importação por planilha, onde o mesmo gestor aparece
repetido em várias linhas/execuções.
"""

from __future__ import annotations

from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.professor import Professor


class ProfessorRepositoryProtocol(Protocol):
    async def obter_ou_criar(self, *, nome: str, email: str, login: str) -> Professor: ...


class ProfessorRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def obter_ou_criar(self, *, nome: str, email: str, login: str) -> Professor:
        stmt = select(Professor).where(Professor.login == login)
        resultado = await self._session.execute(stmt)
        professor = resultado.scalar_one_or_none()
        if professor is not None:
            return professor

        professor = Professor(nome=nome, email=email, login=login)
        self._session.add(professor)
        await self._session.flush()
        return professor
