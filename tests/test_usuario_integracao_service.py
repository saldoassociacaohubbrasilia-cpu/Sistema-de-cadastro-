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
from app.integrations.ludos.exceptions import LudosAPIError  # noqa: E402
from app.integrations.ludos.schemas import (  # noqa: E402
    LudosGroupLinkResult,
    LudosPlayerCreateResult,
)
from app.models.enums import ContextoInstitucional, StatusIntegracaoLudos  # noqa: E402
from app.models.professor import Professor  # noqa: E402
from app.models.turma import Turma  # noqa: E402
from app.models.usuario import Usuario  # noqa: E402
from app.services.usuario_integracao_service import UsuarioIntegracaoService  # noqa: E402


class LudosClientFalso:
    def __init__(self) -> None:
        self.chamadas_criar: list[list] = []
        self.chamadas_vincular: list[list] = []
        self.chamadas_gestor: list[tuple[str, list[str]]] = []
        self.resultados_criar: list[LudosPlayerCreateResult] = []
        self.resultados_vincular: list[LudosGroupLinkResult] = []
        self.erro_vincular_gestor: LudosAPIError | None = None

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

    async def vincular_gestor(self, manager_login, player_logins):
        self.chamadas_gestor.append((manager_login, list(player_logins)))
        if self.erro_vincular_gestor is not None:
            raise self.erro_vincular_gestor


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


def _professor(login: str) -> Professor:
    return Professor(id=uuid.uuid4(), nome=f"Professor {login}", email=f"{login}@escola.gov.br", login=login)


def _turma(codigo: str, contexto: ContextoInstitucional, professor: Professor) -> Turma:
    turma = Turma(id=uuid.uuid4(), codigo=codigo, nome=codigo, contexto=contexto, professor_id=professor.id)
    turma.professor = professor
    return turma


def _usuario(login: str, turma: Turma, professor: Professor) -> Usuario:
    usuario = Usuario(
        id=uuid.uuid4(),
        nome=f"Nome {login}",
        email=f"{login}@escola.gov.br",
        login=login,
        apelido=login,
        contexto=turma.contexto,
        turma_id=turma.id,
        professor_id=professor.id,
        status_integracao=StatusIntegracaoLudos.PENDENTE,
    )
    usuario.turma = turma
    usuario.professor = professor
    return usuario


@pytest.mark.asyncio
async def test_usuario_novo_e_marcado_como_criado_sem_acionar_fallback():
    professor = _professor("professor.a")
    turma = _turma("TURMA_A", ContextoInstitucional.SEEDF, professor)
    usuario = _usuario("aluno1", turma, professor)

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
    professor = _professor("professor.b")
    turma = _turma("TURMA_NOVA", ContextoInstitucional.CVP, professor)
    usuario = _usuario("aluno.existente", turma, professor)

    client = LudosClientFalso()
    client.resultados_criar = [LudosPlayerCreateResult(idPlayer=-55, status="success")]
    client.resultados_vincular = [LudosGroupLinkResult(login="aluno.existente", index=0, status="success")]

    servico = UsuarioIntegracaoService(client, UsuarioRepoFalso(), LogRepoFalso())
    resultado = await servico.sincronizar([usuario])

    assert usuario.id_player_ludos == 55
    assert usuario.status_integracao == StatusIntegracaoLudos.JA_EXISTIA_VINCULADO
    assert resultado.ja_existentes_vinculados == 1
    assert len(client.chamadas_vincular) == 1
    assert client.chamadas_vincular[0][0].txGroupCode == "TURMA_NOVA"


@pytest.mark.asyncio
async def test_resposta_fora_de_ordem_e_mapeada_pelo_index_nao_pela_posicao():
    professor = _professor("professor.c")
    turma = _turma("TURMA_X", ContextoInstitucional.CVP, professor)
    usuario_a = _usuario("aluno.a", turma, professor)
    usuario_b = _usuario("aluno.b", turma, professor)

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
    class LudosClientComFalha(LudosClientFalso):
        async def criar_usuarios(self, payloads):
            raise LudosAPIError("erro simulado", status_code=500, payload={"erro": "simulado"})

    professor = _professor("professor.d")
    turma = _turma("TURMA_Y", ContextoInstitucional.SEEDF, professor)
    usuario = _usuario("aluno.falho", turma, professor)

    log_repo = LogRepoFalso()
    servico = UsuarioIntegracaoService(LudosClientComFalha(), UsuarioRepoFalso(), log_repo)
    resultado = await servico.sincronizar([usuario])

    assert usuario.status_integracao == StatusIntegracaoLudos.FALHA
    assert resultado.falhas == 1
    assert log_repo.registros[0]["sucesso"] is False
    assert log_repo.registros[0]["status_http"] == 500
    assert log_repo.registros[0]["response_payload"] == {"erro": "simulado"}


@pytest.mark.asyncio
async def test_usuarios_criados_com_sucesso_sao_vinculados_ao_professor():
    professor = _professor("professor.gestor")
    turma = _turma("TURMA_G", ContextoInstitucional.SEEDF, professor)
    usuario_a = _usuario("aluno.g1", turma, professor)
    usuario_b = _usuario("aluno.g2", turma, professor)

    client = LudosClientFalso()
    client.resultados_criar = [
        LudosPlayerCreateResult(idPlayer=201, status="success"),
        LudosPlayerCreateResult(idPlayer=202, status="success"),
    ]

    servico = UsuarioIntegracaoService(client, UsuarioRepoFalso(), LogRepoFalso())
    resultado = await servico.sincronizar([usuario_a, usuario_b])

    assert len(client.chamadas_gestor) == 1
    manager_login, logins_enviados = client.chamadas_gestor[0]
    assert manager_login == "professor.gestor"
    assert set(logins_enviados) == {"aluno.g1", "aluno.g2"}
    assert usuario_a.gestor_vinculado_em is not None
    assert usuario_b.gestor_vinculado_em is not None
    assert resultado.gestores_vinculados == 2


@pytest.mark.asyncio
async def test_falha_ao_vincular_gestor_nao_reverte_status_de_criacao():
    professor = _professor("professor.falho")
    turma = _turma("TURMA_F", ContextoInstitucional.CVP, professor)
    usuario = _usuario("aluno.f1", turma, professor)

    client = LudosClientFalso()
    client.resultados_criar = [LudosPlayerCreateResult(idPlayer=301, status="success")]
    client.erro_vincular_gestor = LudosAPIError("gestor inválido", status_code=400, payload={"erro": "manager not found"})

    servico = UsuarioIntegracaoService(client, UsuarioRepoFalso(), LogRepoFalso())
    resultado = await servico.sincronizar([usuario])

    assert usuario.status_integracao == StatusIntegracaoLudos.CRIADO
    assert usuario.gestor_vinculado_em is None
    assert resultado.gestores_vinculados == 0
    assert "aluno.f1" in resultado.falhas_vinculo_gestor


@pytest.mark.asyncio
async def test_usuarios_com_professores_diferentes_geram_chamadas_separadas():
    professor_1 = _professor("professor.um")
    professor_2 = _professor("professor.dois")
    turma_1 = _turma("TURMA_UM", ContextoInstitucional.SEEDF, professor_1)
    turma_2 = _turma("TURMA_DOIS", ContextoInstitucional.CVP, professor_2)
    usuario_1 = _usuario("aluno.p1", turma_1, professor_1)
    usuario_2 = _usuario("aluno.p2", turma_2, professor_2)

    client = LudosClientFalso()
    client.resultados_criar = [
        LudosPlayerCreateResult(idPlayer=401, status="success"),
        LudosPlayerCreateResult(idPlayer=402, status="success"),
    ]

    servico = UsuarioIntegracaoService(client, UsuarioRepoFalso(), LogRepoFalso())
    await servico.sincronizar([usuario_1, usuario_2])

    assert len(client.chamadas_gestor) == 2
    logins_por_gestor = {login: set(logins) for login, logins in client.chamadas_gestor}
    assert logins_por_gestor["professor.um"] == {"aluno.p1"}
    assert logins_por_gestor["professor.dois"] == {"aluno.p2"}
