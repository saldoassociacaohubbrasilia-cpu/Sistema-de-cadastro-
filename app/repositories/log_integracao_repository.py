"""
app/repositories/log_integracao_repository.py

Persistência do log de auditoria (request/response bruto em JSONB) de cada
chamada em lote para a Ludos. Cada registro é salvo (commit) imediatamente
-- o log tem que sobreviver mesmo que algo dê errado depois, na hora de
salvar o estado dos usuários.
"""

from __future__ import annotations

from typing import Any, Optional, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.log_integracao_ludos import LogIntegracaoLudos


class LogIntegracaoRepositoryProtocol(Protocol):
    async def registrar(
        self,
        *,
        endpoint: str,
        request_payload: Any,
        response_payload: Any,
        status_http: Optional[int],
        sucesso: bool,
    ) -> LogIntegracaoLudos: ...


class LogIntegracaoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def registrar(
        self,
        *,
        endpoint: str,
        request_payload: Any,
        response_payload: Any,
        status_http: Optional[int],
        sucesso: bool,
    ) -> LogIntegracaoLudos:
        log = LogIntegracaoLudos(
            endpoint=endpoint,
            request_payload=request_payload,
            response_payload=response_payload,
            status_http=status_http,
            sucesso=sucesso,
        )
        self._session.add(log)
        await self._session.commit()
        return log
