"""
tests/test_usuario_integracao_service.py

Testes do UsuarioIntegracaoService usando fakes que satisfazem os Protocols
(LudosClientProtocol, UsuarioRepositoryProtocol, LogIntegracaoRepositoryProtocol)
-- nenhuma chamada de rede real e nenhum banco de dados são necessários.

Rode com:
    pytest -v
"""

from __future__ import annotations

import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.integrations.ludos.client import LudosLoteResposta  # noqa: E402
from app.integrations.ludos.schemas import (  # noqa: E402
    LudosGroupLinkResult,
    LudosPlayerCreateResult,
)
from app.models.enums import ContextoInstitucional, StatusIntegracaoLudos  # noqa: E402
from app.models.turma import Turma  # noqa: E402
from app.models.usuario import Usuario  # noqa: E402
from app.services.usuario_integracao_service import UsuarioIntegracaoService  # noqa: E402


class LudosClientFalso:
    def __init__(self) -> None:
        self.chamadas_criar: list[list] = []
        self.chamadas_vincular: list[list] = []
        self.resultados_criar: list[LudosPlayerCreateResult] = []
        self.resultados_vincular: list[LudosGroupLinkResult] = []

    async def criar_usuarios(self, payloads):
        self.chamadas_criar.append(payloads)
        return LudosLoteResposta(
            resultados=self.resultados_criar,
            bruto=[r.model_dump() for r in self.resultados_criar],
        )

    async def vincular_a_grupo(self, payloads):
        self.chamadas_vincular.append(payloads)
        return LudosLoteResposta(
            resultados=self.resultados_vincular,
            bruto=[r.model_dump() for r in self.resultados_vincular],
        )


class UsuarioRepoFalso:
    def __init__(self) -> None:
        self.salvos: list[Usuario] | None = None

    async def listar_pendentes_por_turma(self, turma_id):
        return []

    async def salvar_todos(self, usuarios):
        self.salvos = usuarios


class LogRepoFalso:
    def __init__(self) -> None:
        self.registros: list[dict] = []

    async def registrar(self, **kwargs):
        self.registros.append(kwargs)


def _turma(codigo: str, contexto: ContextoInstitucional) -> Turma:
    return Turma(id=uuid.uuid4(), codigo=codigo, nome=codigo, contexto=contexto, professor_id=uuid.uuid4())


def _usuario(login: str, turma: Turma) -> Usuario:
    usuario = Usuario(
        id=uuid.uuid4(),
        nome=f"Nome {login}",
        email=f"{login}@escola.gov.br",
        login=login,
        apelido=login,
        contexto=turma.contexto,
        turma_id=turma.id,
        professor_id=turma.professor_id,
        status_integracao=StatusIntegracaoLudos.PENDENTE,
    )
    usuario.turma = turma
    return usuario


@pytest.mark.asyncio
async def test_usuario_novo_e_marcado_como_criado_sem_acionar_fallback():
    turma = _turma("TURMA_A", ContextoInstitucional.SEEDF)
    usuario = _usuario("aluno1", turma)

    client = LudosClientFalso()
    client.resultados_criar = [LudosPlayerCreateResult(idPlayer=101, status="success")]

    servico = UsuarioIntegracaoService(client, UsuarioRepoFalso(), LogRepoFalso())
    resultado = await servico.sincronizar([usuario])

    assert usuario.status_integracao == StatusIntegracaoLudos.CRIADO
    assert usuario.id_player_ludos == 101
    assert resultado.criados == 1
    assert resultado.falhas == 0
    assert not client.chamadas_vincular


@pytest.mark.asyncio
async def test_id_negativo_aciona_fallback_e_resolve_o_id_real_com_abs():
    turma = _turma("TURMA_NOVA", ContextoInstitucional.CVP)
    usuario = _usuario("aluno.existente", turma)

    client = LudosClientFalso()
    client.resultados_criar = [LudosPlayerCreateResult(idPlayer=-55, status="success")]
    client.resultados_vincular = [LudosGroupLinkResult(login="aluno.existente", index=0, status="success")]

    servico = UsuarioIntegracaoService(client, UsuarioRepoFalso(), LogRepoFalso())
    resultado = await servico.sincronizar([usuario])

    assert usuario.id_player_ludos == 55
    assert usuario.status_integracao == StatusIntegracaoLudos.JA_EXISTIA_VINCULADO
    assert resultado.ja_existentes_vinculados == 1
    assert len(client.chamadas_vincular) == 1
    assert client.chamadas_vincular[0][0].groupCode == "TURMA_NOVA"


@pytest.mark.asyncio
async def test_resposta_fora_de_ordem_e_mapeada_pelo_index_nao_pela_posicao():
    turma = _turma("TURMA_X", ContextoInstitucional.CVP)
    usuario_a = _usuario("aluno.a", turma)
    usuario_b = _usuario("aluno.b", turma)

    client = LudosClientFalso()
    client.resultados_criar = [
        LudosPlayerCreateResult(idPlayer=-10, status="success"),
        LudosPlayerCreateResult(idPlayer=-20, status="success"),
    ]
    # Resposta de propósito fora de ordem: o índice 1 (aluno.b) vem primeiro.
    client.resultados_vincular = [
        LudosGroupLinkResult(login="aluno.b", index=1, status="group not found"),
        LudosGroupLinkResult(login="aluno.a", index=0, status="success"),
    ]

    servico = UsuarioIntegracaoService(client, UsuarioRepoFalso(), LogRepoFalso())
    resultado = await servico.sincronizar([usuario_a, usuario_b])

    assert usuario_a.status_integracao == StatusIntegracaoLudos.JA_EXISTIA_VINCULADO
    assert usuario_b.status_integracao == StatusIntegracaoLudos.FALHA
    assert resultado.falhas == 1
    assert "aluno.b" in resultado.usuarios_com_falha


@pytest.mark.asyncio
async def test_lote_registra_log_de_auditoria_em_sucesso_e_em_falha():
    from app.integrations.ludos.exceptions import LudosAPIError

    class LudosClientComFalha(LudosClientFalso):
        async def criar_usuarios(self, payloads):
            raise LudosAPIError("erro simulado", status_code=500, payload={"erro": "simulado"})

    turma = _turma("TURMA_Y", ContextoInstitucional.SEEDF)
    usuario = _usuario("aluno.falho", turma)

    log_repo = LogRepoFalso()
    servico = UsuarioIntegracaoService(LudosClientComFalha(), UsuarioRepoFalso(), log_repo)
    resultado = await servico.sincronizar([usuario])

    assert usuario.status_integracao == StatusIntegracaoLudos.FALHA
    assert resultado.falhas == 1
    assert log_repo.registros[0]["sucesso"] is False
    assert log_repo.registros[0]["status_http"] == 500
    assert log_repo.registros[0]["response_payload"] == {"erro": "simulado"}
