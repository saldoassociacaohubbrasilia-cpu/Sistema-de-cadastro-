"""
app/integrations/ludos/client.py

Cliente HTTP assíncrono (httpx) para a API da Ludos. Mesmo princípio do
client.py síncrono na raiz do projeto -- um método por endpoint, zero regra
de negócio aqui -- só que async e devolvendo tanto os resultados já
tipados (Pydantic) quanto o corpo bruto da resposta (`bruto`), porque o
log de auditoria em JSONB (requisito 4) precisa do JSON exatamente como a
Ludos devolveu, não só dos campos que o domínio local usa.

`LudosClientProtocol` existe para que o `UsuarioIntegracaoService` dependa
de uma abstração (Dependency Inversion), não desta implementação concreta
-- em teste, um client falso que satisfaça o Protocol basta, sem precisar
mockar `httpx`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Generic, Optional, Protocol, TypeVar

import httpx

from app.core.config import Settings
from app.integrations.ludos.exceptions import LudosAPIError, LudosBatchLimitExceededError
from app.integrations.ludos.schemas import (
    LudosGroupLinkRequest,
    LudosGroupLinkResult,
    LudosManagerAssignRequest,
    LudosPlayerCreateRequest,
    LudosPlayerCreateResult,
)

logger = logging.getLogger(__name__)

TAMANHO_MAXIMO_LOTE = 500

T = TypeVar("T")


@dataclass
class LudosLoteResposta(Generic[T]):
    """Resposta de uma chamada em lote: resultados tipados + JSON bruto (para auditoria)."""

    resultados: list[T]
    bruto: Any


class LudosClientProtocol(Protocol):
    """Abstração que o service usa -- ver docstring do módulo."""

    async def criar_usuarios(
        self, payloads: list[LudosPlayerCreateRequest]
    ) -> LudosLoteResposta[LudosPlayerCreateResult]: ...

    async def vincular_a_grupo(
        self, payloads: list[LudosGroupLinkRequest]
    ) -> LudosLoteResposta[LudosGroupLinkResult]: ...

    async def vincular_gestor(self, manager_login: str, player_logins: list[str]) -> None: ...


class LudosAPIClient:
    """Wrapper HTTP fino e assíncrono sobre a API da Ludos."""

    def __init__(self, settings: Settings, http_client: Optional[httpx.AsyncClient] = None) -> None:
        self._settings = settings
        # Se um httpx.AsyncClient for injetado (ex.: em testes de integração
        # com `httpx.MockTransport`), este client não é dono do ciclo de
        # vida dele e não deve fechá-lo em `close()`.
        self._http_e_proprio = http_client is None
        self._http = http_client or httpx.AsyncClient(
            base_url=settings.ludos_api_base_url,
            timeout=settings.ludos_api_timeout,
            headers={
                settings.ludos_subscription_header: settings.ludos_api_key,
                "Content-Type": "application/json",
            },
        )

    async def __aenter__(self) -> "LudosAPIClient":
        return self

    async def __aexit__(self, *_exc_info: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._http_e_proprio:
            await self._http.aclose()

    # ------------------------------------------------------------------
    # Núcleo interno de requisições
    # ------------------------------------------------------------------
    async def _post(self, endpoint: str, json_body: Any) -> Any:
        try:
            resposta = await self._http.post(endpoint, json=json_body)
            resposta.raise_for_status()
        except httpx.HTTPStatusError as erro_http:
            detalhe = _corpo_seguro(erro_http.response)
            logger.error("Erro HTTP em POST %s: %s", endpoint, erro_http)
            raise LudosAPIError(
                f"Erro HTTP ao chamar {endpoint}",
                status_code=erro_http.response.status_code,
                payload=detalhe,
            ) from erro_http
        except httpx.HTTPError as erro_conexao:
            logger.error("Falha de conexão em POST %s: %s", endpoint, erro_conexao)
            raise LudosAPIError(f"Falha de conexão ao chamar {endpoint}: {erro_conexao}") from erro_conexao

        if not resposta.content:
            return None
        return resposta.json()

    # ------------------------------------------------------------------
    # Endpoint A: POST /api3/player/create
    # ------------------------------------------------------------------
    async def criar_usuarios(
        self, payloads: list[LudosPlayerCreateRequest]
    ) -> LudosLoteResposta[LudosPlayerCreateResult]:
        if len(payloads) > TAMANHO_MAXIMO_LOTE:
            raise LudosBatchLimitExceededError(
                f"Lote de criação excede o máximo de {TAMANHO_MAXIMO_LOTE} usuários "
                f"(recebido: {len(payloads)})."
            )

        corpo = {"players": [p.model_dump() for p in payloads]}
        bruto = await self._post("/api3/player/create", corpo)
        resultados = [LudosPlayerCreateResult.model_validate(item) for item in (bruto or [])]
        return LudosLoteResposta(resultados=resultados, bruto=bruto)

    # ------------------------------------------------------------------
    # Endpoint B: POST /api3/player/add-player-group
    # ------------------------------------------------------------------
    async def vincular_a_grupo(
        self, payloads: list[LudosGroupLinkRequest]
    ) -> LudosLoteResposta[LudosGroupLinkResult]:
        if len(payloads) > TAMANHO_MAXIMO_LOTE:
            raise LudosBatchLimitExceededError(
                f"Lote de vinculação excede o máximo de {TAMANHO_MAXIMO_LOTE} usuários "
                f"(recebido: {len(payloads)})."
            )

        corpo = {"users": [p.model_dump() for p in payloads]}
        bruto = await self._post("/api3/player/add-player-group", corpo)
        resultados = [LudosGroupLinkResult.model_validate(item) for item in (bruto or [])]
        return LudosLoteResposta(resultados=resultados, bruto=bruto)

    # ------------------------------------------------------------------
    # POST /api3/player/assign-players-manager
    # ------------------------------------------------------------------
    async def vincular_gestor(self, manager_login: str, player_logins: list[str]) -> None:
        """Associa um gestor (professor) a até 500 jogadores. Sucesso = 204 sem corpo."""
        if len(player_logins) > TAMANHO_MAXIMO_LOTE:
            raise LudosBatchLimitExceededError(
                f"Lote de vínculo de gestor excede o máximo de {TAMANHO_MAXIMO_LOTE} jogadores "
                f"(recebido: {len(player_logins)})."
            )

        corpo = LudosManagerAssignRequest(managerLogin=manager_login, playerLogins=player_logins).model_dump()
        await self._post("/api3/player/assign-players-manager", corpo)


def _corpo_seguro(resposta: httpx.Response) -> Any:
    try:
        return resposta.json()
    except ValueError:
        return resposta.text
