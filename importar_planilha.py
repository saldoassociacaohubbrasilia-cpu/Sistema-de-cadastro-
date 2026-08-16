"""
importar_planilha.py

Ponte entre o fluxo antigo por planilha (gerador_login.py) e o sistema
novo em app/: lê a listagem bruta de alunos, gera login (preenchendo só o
que faltar), grava Professor/Turma/Usuario no Postgres -- de forma
idempotente, pode rodar de novo sobre a mesma planilha sem duplicar -- e
sincroniza com a Ludos usando o UsuarioIntegracaoService (criação + o
fallback de vínculo à turma + vínculo de gestor, tudo com log de
auditoria em JSONB).

Diferença para cadastrar_turma.py: aquele manda direto para a Ludos, sem
nenhum rastro local. Este grava tudo no banco primeiro -- e só chama a
Ludos se SOMENTE_SIMULAR = False.

Rode com:
    python importar_planilha.py

Pré-requisitos:
    - .env configurado (LUDOS_API_KEY, LUDOS_API_BASE_URL, DATABASE_URL)
    - Tabelas criadas: python -m app.db.init_db
    - Preencha a CONFIGURACAO EDITAVEL abaixo para a escola/turma do dia
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pandas as pd

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.integrations.ludos.client import LudosAPIClient
from app.models.enums import ContextoInstitucional
from app.models.usuario import Usuario
from app.repositories.log_integracao_repository import LogIntegracaoRepository
from app.repositories.professor_repository import ProfessorRepository
from app.repositories.turma_repository import TurmaRepository
from app.repositories.usuario_repository import UsuarioRepository
from app.services.usuario_integracao_service import UsuarioIntegracaoService
from gerador_login import (
    find_column,
    gerar_logins,
    gerar_logins_cvp,
    load_excel_with_detected_header,
    normalize_token,
)

BASE_DIR = Path(__file__).parent


# =========================
# CONFIGURACAO EDITAVEL
# =========================
NOME_BASE = "NOME_DA_ESCOLA_listagem_alunos"
ARQ_ORIGEM = BASE_DIR / f"{NOME_BASE}.xlsx"
ARQ_COM_LOGINS = BASE_DIR / f"{NOME_BASE}_com_logins.xlsx"  # salvo automaticamente, para auditoria

EMAIL_PADRAO = "seu_email@exemplo.com"
SIGLA_ESCOLA_OVERRIDE = ""

# Nomes possiveis de coluna na planilha de origem
COL_REGIONAL_OPCOES = ["Regional"]  # so usado para CONTEXTO = SEEDF
COL_ESCOLA_OPCOES = ["Codigo Escola", "Nome da Escola", "Sigla da Escola", "Escola"]  # so SEEDF
COL_TURMA_OPCOES = ["Turma"]
COL_NOME_OPCOES = ["Nome completo do(a) aluno(a)", "Nome completo do aluno"]
COL_NASCIMENTO_OPCOES = ["Data de Nascimento", "Data Nascimento", "Nascimento", "Data Nasc"]  # so CVP

# Codigo de turma na plataforma
CODIGOS_POR_TURMA = {
    "K": "CODIGO_TURMA_K",
    "E": "CODIGO_TURMA_E",
}

# Gestor por turma (login/e-mail dele NA LUDOS -- vira Professor.login)
GESTORES_POR_TURMA = {
    "A": "gestor_a@exemplo.com",
    "B": "gestor_b@exemplo.com",
}

# A planilha nao tem coluna de contexto -- fixo por execucao (rode o
# script uma vez por instituicao se a mesma planilha misturar as duas).
CONTEXTO = ContextoInstitucional.SEEDF  # ou ContextoInstitucional.CVP

# Caixa de e-mail (EMAIL_PADRAO) e compartilhada entre todos os alunos --
# deixe False para nao mandar 1 e-mail por aluno cadastrado.
ENVIAR_EMAIL_NA_CRIACAO = False

# Enquanto True: grava Professor/Turma/Usuario no banco (status PENDENTE),
# mas NAO chama a Ludos. Rode com True primeiro, confira o banco, e so
# depois mude para False para sincronizar de fato.
SOMENTE_SIMULAR = True


def validar_arquivo(caminho: Path) -> None:
    if not caminho.exists():
        raise FileNotFoundError(
            f"\n[ERRO] Arquivo nao encontrado: {caminho}"
            f"\n       Verifique se o arquivo esta na pasta: {caminho.parent}"
            f"\n       Arquivos .xlsx encontrados na pasta:"
            + "".join(f"\n         - {p.name}" for p in caminho.parent.glob("*.xlsx"))
        )


def obter_codigo_turma(turma_normalizada: str) -> str:
    mapa = {normalize_token(k): str(v).strip() for k, v in CODIGOS_POR_TURMA.items()}
    return mapa.get(turma_normalizada, "")


def obter_gestor_turma(turma_normalizada: str) -> str:
    mapa = {normalize_token(k): str(v).strip() for k, v in GESTORES_POR_TURMA.items()}
    return mapa.get(turma_normalizada, "")


async def importar(df: pd.DataFrame, login_col: str, nome_col: str, turma_col: str) -> list[Usuario]:
    turmas_sem_codigo: set[str] = set()
    turmas_sem_gestor: set[str] = set()
    ja_importados = 0

    async with get_session_factory()() as session:
        professor_repo = ProfessorRepository(session)
        turma_repo = TurmaRepository(session)
        usuario_repo = UsuarioRepository(session)

        usuarios_novos: list[Usuario] = []

        for _, linha in df.iterrows():
            login = str(linha[login_col]).strip()
            if not login or login.lower() == "nan":
                continue

            nome = str(linha[nome_col]).strip()
            turma_norm = normalize_token(linha[turma_col])

            codigo_turma = obter_codigo_turma(turma_norm)
            if not codigo_turma:
                turmas_sem_codigo.add(turma_norm)
                continue

            gestor_login = obter_gestor_turma(turma_norm)
            if not gestor_login:
                turmas_sem_gestor.add(turma_norm)
                continue

            if await usuario_repo.obter_por_login(login) is not None:
                ja_importados += 1
                continue

            professor = await professor_repo.obter_ou_criar(nome=gestor_login, email=gestor_login, login=gestor_login)
            turma = await turma_repo.obter_ou_criar(
                codigo=codigo_turma, nome=codigo_turma, contexto=CONTEXTO, professor_id=professor.id
            )

            usuario = Usuario(
                nome=nome,
                email=EMAIL_PADRAO,
                login=login,
                apelido=nome,
                contexto=CONTEXTO,
                turma_id=turma.id,
                professor_id=professor.id,
            )
            usuario.turma = turma
            usuario.professor = professor
            session.add(usuario)
            usuarios_novos.append(usuario)

        await session.commit()

        if turmas_sem_codigo:
            print("[AVISO] Turmas sem codigo configurado em CODIGOS_POR_TURMA (alunos NAO importados):")
            for t in sorted(turmas_sem_codigo):
                print(f"  - {t}")
        if turmas_sem_gestor:
            print("[AVISO] Turmas sem gestor configurado em GESTORES_POR_TURMA (alunos NAO importados):")
            for t in sorted(turmas_sem_gestor):
                print(f"  - {t}")
        if ja_importados:
            print(f"[INFO] {ja_importados} aluno(s) ja importado(s) localmente antes -- ignorados.")

        print(f"[OK] {len(usuarios_novos)} usuario(s) novo(s) gravado(s) no banco (status PENDENTE).")

        if SOMENTE_SIMULAR:
            print("\n" + "=" * 60)
            print("[SIMULACAO] SOMENTE_SIMULAR = True -- nada foi enviado a Ludos.")
            print("            Confira o banco e, se estiver correto, mude para False e rode de novo.")
            print("=" * 60)
            return usuarios_novos

        if not usuarios_novos:
            print("[INFO] Nenhum usuario novo para sincronizar.")
            return usuarios_novos

        settings = get_settings()
        async with LudosAPIClient(settings) as ludos_client:
            service = UsuarioIntegracaoService(
                ludos_client=ludos_client,
                usuario_repo=usuario_repo,
                log_repo=LogIntegracaoRepository(session),
            )
            resultado = await service.sincronizar(usuarios_novos, enviar_email=ENVIAR_EMAIL_NA_CRIACAO)

            print("\n" + "=" * 60)
            print("[OK] Sincronizacao com a Ludos concluida.")
            print(f"     Criados: {resultado.criados}")
            print(f"     Ja existentes vinculados a turma: {resultado.ja_existentes_vinculados}")
            print(f"     Gestores vinculados: {resultado.gestores_vinculados}")
            print(f"     Falhas (criacao/vinculo a turma): {resultado.falhas} -- {resultado.usuarios_com_falha}")
            print(f"     Falhas (vinculo de gestor): {resultado.falhas_vinculo_gestor}")
            print("=" * 60)

        return usuarios_novos


async def main() -> None:
    print("[INFO] ===== IMPORTACAO planilha -> banco -> Ludos =====")

    validar_arquivo(ARQ_ORIGEM)
    print(f"[INFO] Lendo arquivo de origem: {ARQ_ORIGEM.name}")
    df = load_excel_with_detected_header(ARQ_ORIGEM)
    print(f"[OK] {len(df)} linhas carregadas.")

    turma_col = find_column(df, COL_TURMA_OPCOES)
    nome_col = find_column(df, COL_NOME_OPCOES)

    print("[INFO] Gerando/validando logins...")
    if CONTEXTO == ContextoInstitucional.SEEDF:
        regional_col = find_column(df, COL_REGIONAL_OPCOES)
        escola_col = find_column(df, COL_ESCOLA_OPCOES)
        df, login_col = gerar_logins(
            df, regional_col, escola_col, turma_col, nome_col, sigla_escola_override=SIGLA_ESCOLA_OVERRIDE,
        )
    else:  # CVP -- formato cvpDDMMAA.primeironome.ultimosobrenome, a partir da data de nascimento
        nascimento_col = find_column(df, COL_NASCIMENTO_OPCOES)
        df, login_col = gerar_logins_cvp(df, nascimento_col, nome_col)

    print(f"[INFO] Salvando arquivo com logins (auditoria): {ARQ_COM_LOGINS.name}")
    df.to_excel(ARQ_COM_LOGINS, index=False)

    await importar(df, login_col, nome_col, turma_col)


if __name__ == "__main__":
    asyncio.run(main())
