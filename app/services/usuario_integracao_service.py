"""
app/services/usuario_integracao_service.py

Orquestração do cadastro em lote de Usuários na Ludos Pro. É aqui que mora
a regra de negócio pedida:

  1. Monta o lote (até 500 por chamada) e chama POST /player/create.
  2. Para cada resultado:
     - idPlayer > 0  -> usuário novo, criado com sucesso.
     - idPlayer < 0  -> usuário JÁ EXISTIA na Ludos (ID real = abs(idPlayer)).
       Fallback: chama POST /player/add-player-group para garantir que
       esse usuário existente receba o grupo da turma nova.
  3. A resposta de /add-player-group traz um `index` por item -- ele é
     usado para mapear cada resultado de volta ao Usuário correspondente
     no array que foi enviado (não se assume que a ordem da resposta bate
     com a da requisição).
  4. Toda chamada (sucesso ou erro) é registrada via LogIntegracaoRepository,
     com o request e o response brutos -- é isso que permite depois
     rastrear, por exemplo, quais logins vieram com "group not found".

Depende só de Protocols (LudosClientProtocol, UsuarioRepositoryProtocol,
LogIntegracaoRepositoryProtocol) -- não da implementação concreta do
client HTTP nem do SQLAlchemy -- o que segue o Dependency Inversion
Principle e torna a classe inteira testável com fakes simples (ver
tests/test_usuario_integracao_service.py).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.integrations.ludos.client import LudosClientProtocol
from app.integrations.ludos.exceptions import LudosAPIError
from app.integrations.ludos.schemas import LudosGroupLinkRequest, LudosPlayerCreateRequest
from app.models.enums import StatusIntegracaoLudos
from app.models.usuario import Usuario
from app.repositories.log_integracao_repository import LogIntegracaoRepositoryProtocol
from app.repositories.usuario_repository import UsuarioRepositoryProtocol

logger = logging.getLogger(__name__)

TAMANHO_MAXIMO_LOTE = 500


class ResultadoSincronizacao(BaseModel):
    """Resumo de uma chamada a `UsuarioIntegracaoService.sincronizar`."""

    total: int = 0
    criados: int = 0
    ja_existentes_vinculados: int = 0
    falhas: int = 0
    usuarios_com_falha: list[str] = Field(default_factory=list)  # logins
    gestores_vinculados: int = 0
    falhas_vinculo_gestor: list[str] = Field(default_factory=list)  # logins


def _agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _dividir_em_lotes(itens: list[Usuario], tamanho: int = TAMANHO_MAXIMO_LOTE) -> list[list[Usuario]]:
    return [itens[i : i + tamanho] for i in range(0, len(itens), tamanho)]


class UsuarioIntegracaoService:
    def __init__(
        self,
        ludos_client: LudosClientProtocol,
        usuario_repo: UsuarioRepositoryProtocol,
        log_repo: LogIntegracaoRepositoryProtocol,
    ) -> None:
        self._ludos = ludos_client
        self._usuarios_repo = usuario_repo
        self._logs_repo = log_repo

    async def sincronizar(self, usuarios: list[Usuario], *, enviar_email: bool = True) -> ResultadoSincronizacao:
        """
        Cadastra/vincula `usuarios` na Ludos e persiste o status resultante.

        `enviar_email=False` é importante quando `Usuario.email` é uma caixa
        compartilhada entre vários usuários (ex.: importação em lote por
        planilha) -- deixar `True` nesse caso manda um e-mail por usuário
        cadastrado para a mesma caixa.
        """
        resultado = ResultadoSincronizacao(total=len(usuarios))

        for lote in _dividir_em_lotes(usuarios):
            usuarios_para_vincular = await self._criar_lote(lote, resultado, enviar_email=enviar_email)
            if usuarios_para_vincular:
                await self._vincular_fallback(usuarios_para_vincular, resultado)

        await self._vincular_gestores(usuarios, resultado)

        if usuarios:
            await self._usuarios_repo.salvar_todos(usuarios)

        return resultado

    # ------------------------------------------------------------------
    async def _criar_lote(
        self, lote: list[Usuario], resultado: ResultadoSincronizacao, *, enviar_email: bool
    ) -> list[Usuario]:
        payloads = [self._montar_payload_criacao(u, enviar_email=enviar_email) for u in lote]
        request_bruto = {"players": [p.model_dump() for p in payloads]}

        try:
            resposta = await self._ludos.criar_usuarios(payloads)
        except LudosAPIError as erro:
            await self._logs_repo.registrar(
                endpoint="/api3/player/create",
                request_payload=request_bruto,
                response_payload=erro.payload,
                status_http=erro.status_code,
                sucesso=False,
            )
            logger.error("Falha ao criar lote de %d usuário(s) na Ludos: %s", len(lote), erro)
            self._marcar_falha(lote, resultado)
            return []

        await self._logs_repo.registrar(
            endpoint="/api3/player/create",
            request_payload=request_bruto,
            response_payload=resposta.bruto,
            status_http=200,
            sucesso=True,
        )

        if len(resposta.resultados) != len(lote):
            logger.warning(
                "POST /player/create devolveu %d item(ns) para um lote de %d usuário(s); "
                "a correlação por posição pode ficar imprecisa para os itens excedentes.",
                len(resposta.resultados),
                len(lote),
            )

        usuarios_para_vincular: list[Usuario] = []
        for usuario, item in zip(lote, resposta.resultados):
            usuario.ultima_sincronizacao_em = _agora_utc()
            if item.usuario_ja_existia:
                usuario.id_player_ludos = item.id_player_real
                usuarios_para_vincular.append(usuario)
            else:
                usuario.id_player_ludos = item.idPlayer
                usuario.status_integracao = StatusIntegracaoLudos.CRIADO
                resultado.criados += 1

        return usuarios_para_vincular

    # ------------------------------------------------------------------
    async def _vincular_fallback(self, usuarios: list[Usuario], resultado: ResultadoSincronizacao) -> None:
        payloads = [LudosGroupLinkRequest(txLogin=u.login, txGroupCode=u.turma.codigo) for u in usuarios]
        # Mapa index-do-request -> Usuario, para reconciliar a resposta pelo
        # campo `index` (não pela ordem em que ela chega).
        indice_para_usuario = dict(enumerate(usuarios))
        request_bruto = {"users": [p.model_dump() for p in payloads]}

        try:
            resposta = await self._ludos.vincular_a_grupo(payloads)
        except LudosAPIError as erro:
            await self._logs_repo.registrar(
                endpoint="/api3/player/add-player-group",
                request_payload=request_bruto,
                response_payload=erro.payload,
                status_http=erro.status_code,
                sucesso=False,
            )
            logger.error("Falha ao vincular %d usuário(s) existente(s) à nova turma: %s", len(usuarios), erro)
            self._marcar_falha(usuarios, resultado)
            return

        await self._logs_repo.registrar(
            endpoint="/api3/player/add-player-group",
            request_payload=request_bruto,
            response_payload=resposta.bruto,
            status_http=200,
            sucesso=True,
        )

        for item in resposta.resultados:
            usuario = indice_para_usuario.get(item.index)
            if usuario is None:
                logger.warning(
                    "Índice %d retornado por /add-player-group não corresponde a nenhum "
                    "usuário do lote enviado -- ignorado.",
                    item.index,
                )
                continue

            usuario.ultima_sincronizacao_em = _agora_utc()
            if item.sucesso:
                usuario.status_integracao = StatusIntegracaoLudos.JA_EXISTIA_VINCULADO
                resultado.ja_existentes_vinculados += 1
            else:
                usuario.status_integracao = StatusIntegracaoLudos.FALHA
                resultado.falhas += 1
                resultado.usuarios_com_falha.append(usuario.login)
                if item.grupo_nao_encontrado:
                    logger.warning(
                        "Turma '%s' não encontrada na Ludos ao vincular o usuário '%s'.",
                        usuario.turma.codigo,
                        usuario.login,
                    )

    # ------------------------------------------------------------------
    async def _vincular_gestores(self, usuarios: list[Usuario], resultado: ResultadoSincronizacao) -> None:
        """
        Vincula à Ludos, via /player/assign-players-manager, o Professor de
        cada usuário que foi criado ou já existia e ficou vinculado à turma
        com sucesso. Agrupado por professor (um usuário pode, em tese, ter
        um professor diferente do da própria turma) para minimizar chamadas.
        """
        elegiveis = [
            u
            for u in usuarios
            if u.status_integracao in (StatusIntegracaoLudos.CRIADO, StatusIntegracaoLudos.JA_EXISTIA_VINCULADO)
        ]
        if not elegiveis:
            return

        por_professor: dict[str, list[Usuario]] = defaultdict(list)
        for usuario in elegiveis:
            por_professor[usuario.professor.login].append(usuario)

        for manager_login, usuarios_do_professor in por_professor.items():
            for sublote in _dividir_em_lotes(usuarios_do_professor):
                await self._vincular_gestor_em_lote(manager_login, sublote, resultado)

    async def _vincular_gestor_em_lote(
        self, manager_login: str, usuarios: list[Usuario], resultado: ResultadoSincronizacao
    ) -> None:
        logins = [u.login for u in usuarios]
        request_bruto = {"managerLogin": manager_login, "playerLogins": logins}

        try:
            await self._ludos.vincular_gestor(manager_login, logins)
        except LudosAPIError as erro:
            await self._logs_repo.registrar(
                endpoint="/api3/player/assign-players-manager",
                request_payload=request_bruto,
                response_payload=erro.payload,
                status_http=erro.status_code,
                sucesso=False,
            )
            logger.error("Falha ao vincular gestor '%s' a %d usuário(s): %s", manager_login, len(logins), erro)
            resultado.falhas_vinculo_gestor.extend(logins)
            return

        await self._logs_repo.registrar(
            endpoint="/api3/player/assign-players-manager",
            request_payload=request_bruto,
            response_payload=None,
            status_http=204,
            sucesso=True,
        )

        agora = _agora_utc()
        for usuario in usuarios:
            usuario.gestor_vinculado_em = agora
        resultado.gestores_vinculados += len(usuarios)

    # ------------------------------------------------------------------
    @staticmethod
    def _marcar_falha(usuarios: list[Usuario], resultado: ResultadoSincronizacao) -> None:
        for usuario in usuarios:
            usuario.status_integracao = StatusIntegracaoLudos.FALHA
        resultado.falhas += len(usuarios)
        resultado.usuarios_com_falha.extend(u.login for u in usuarios)

    @staticmethod
    def _montar_payload_criacao(usuario: Usuario, *, enviar_email: bool) -> LudosPlayerCreateRequest:
        return LudosPlayerCreateRequest(
            txLogin=usuario.login,
            txEmail=usuario.email,
            txName=usuario.nome,
            txNickName=usuario.apelido,
            txGroupCode=[usuario.turma.codigo, usuario.contexto.value],
            isSendEmail=enviar_email,
        )
