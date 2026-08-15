"""
cadastrar_turma.py

Sistema de cadastro -- ponto de entrada UNICO. Substitui o fluxo manual
de 3 passos:

    1. criacao_logins.py                  -> gera login
    2. atribuicao_usuarios_plataforma.py   -> cadastra aluno + turma (import manual)
    3. atribuicao_gestores_turmas.py       -> vincula gestor (import manual)

Fluxo agora:

    listagem bruta de alunos
        -> gera login (preenche so o que estiver faltando)
        -> salva "<NOME_BASE>_com_logins.xlsx" (auditoria, igual antes)
        -> cadastra direto na Ludos via API, JA com turma + gestor
           na mesma chamada de criacao

Rode com:
    python cadastrar_turma.py

Pré-requisitos:
    - .env configurado (LUDOS_API_KEY, LUDOS_API_BASE_URL) -- veja .env.example
    - Preencha a CONFIGURACAO EDITAVEL abaixo para a escola/turma do dia
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from gerador_login import (
    find_column,
    gerar_logins,
    load_excel_with_detected_header,
    normalize_token,
)
from models import PlayerCreateData
from player_service import PlayerService

BASE_DIR = Path(__file__).parent


# =========================
# CONFIGURACAO EDITAVEL -- exemplo. Ajuste para a escola/turma do dia
# (mantenha os valores reais fora do git; este arquivo e publico).
# =========================
NOME_BASE = "NOME_DA_ESCOLA_listagem_alunos"
ARQ_ORIGEM = BASE_DIR / f"{NOME_BASE}.xlsx"
ARQ_COM_LOGINS = BASE_DIR / f"{NOME_BASE}_com_logins.xlsx"  # salvo automaticamente, para auditoria

EMAIL_PADRAO = "seu_email@exemplo.com"
SIGLA_ESCOLA_OVERRIDE = ""

# Nomes possiveis de coluna na planilha de origem (mesma logica do
# find_column original -- ajuste se sua planilha usar outros nomes)
COL_REGIONAL_OPCOES = ["Regional"]
COL_ESCOLA_OPCOES = ["Codigo Escola", "Nome da Escola", "Sigla da Escola", "Escola"]
COL_TURMA_OPCOES = ["Turma"]
COL_NOME_OPCOES = ["Nome completo do(a) aluno(a)", "Nome completo do aluno"]

# Codigo de turma na plataforma (igual ao atribuicao_usuarios_plataforma.py)
CODIGOS_POR_TURMA = {
    "K": "CODIGO_TURMA_K",
    "E": "CODIGO_TURMA_E",
}

# Gestor por turma -- pode ser login OU e-mail (igual ao
# atribuicao_gestores_turmas.py); o codigo de grupo e sanitizado
# automaticamente pelo PlayerService.grupo_do_gestor()
GESTORES_POR_TURMA = {
    "A": "gestor_a@exemplo.com",
    "B": "gestor_b@exemplo.com",
}

TAMANHO_LOTE = 500  # limite da propria API da Ludos por chamada

# Caixa de e-mail (EMAIL_PADRAO) e compartilhada entre todos os alunos --
# deixe False para nao mandar 1 e-mail por aluno cadastrado.
ENVIAR_EMAIL_NA_CRIACAO = False

# Enquanto True, o script so MOSTRA o que seria enviado (nao chama a API).
# Rode com True primeiro, confira o resumo, e so depois mude para False.
SOMENTE_SIMULAR = True


# =========================
# FUNCOES AUXILIARES
# =========================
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


def montar_jogadores(df: pd.DataFrame, login_col: str, nome_col: str, turma_col: str) -> list[PlayerCreateData]:
    jogadores: list[PlayerCreateData] = []
    turmas_sem_codigo: set[str] = set()
    turmas_sem_gestor: set[str] = set()
    alunos_sem_login = 0

    for _, linha in df.iterrows():
        login = str(linha[login_col]).strip()
        if not login or login.lower() == "nan":
            alunos_sem_login += 1
            continue

        nome = str(linha[nome_col]).strip()
        turma_norm = normalize_token(linha[turma_col])

        codigo_turma = obter_codigo_turma(turma_norm)
        if not codigo_turma:
            turmas_sem_codigo.add(turma_norm)
            continue

        grupos = [codigo_turma]

        login_gestor = obter_gestor_turma(turma_norm)
        if login_gestor:
            grupos.append(PlayerService.grupo_do_gestor(login_gestor))
        else:
            turmas_sem_gestor.add(turma_norm)

        jogadores.append(
            PlayerCreateData(
                txLogin=login,
                txEmail=EMAIL_PADRAO,
                txName=nome,
                txNickName=nome,
                txGroupCode=grupos,
                isSendEmail=ENVIAR_EMAIL_NA_CRIACAO,
            )
        )

    if alunos_sem_login:
        print(f"[AVISO] {alunos_sem_login} aluno(s) ainda sem login apos a geracao -- NAO enviados.")
    if turmas_sem_codigo:
        print("[AVISO] Turmas sem codigo configurado em CODIGOS_POR_TURMA (alunos NAO enviados):")
        for t in sorted(turmas_sem_codigo):
            print(f"  - {t}")
    if turmas_sem_gestor:
        print("[AVISO] Turmas sem gestor configurado em GESTORES_POR_TURMA (aluno enviado SEM vinculo de gestor):")
        for t in sorted(turmas_sem_gestor):
            print(f"  - {t}")

    return jogadores


def dividir_em_lotes(itens: list[PlayerCreateData], tamanho: int = TAMANHO_LOTE):
    for i in range(0, len(itens), tamanho):
        yield itens[i : i + tamanho]


# =========================
# FUNCAO PRINCIPAL
# =========================
def main() -> None:
    print("[INFO] ===== SISTEMA DE CADASTRO -- login + turma + gestor via API =====")

    # ---- Passo 1: gerar login (mesma logica do criacao_logins.py) ----
    validar_arquivo(ARQ_ORIGEM)
    print(f"[INFO] Lendo arquivo de origem: {ARQ_ORIGEM.name}")
    df = load_excel_with_detected_header(ARQ_ORIGEM)
    print(f"[OK] {len(df)} linhas carregadas.")

    regional_col = find_column(df, COL_REGIONAL_OPCOES)
    escola_col = find_column(df, COL_ESCOLA_OPCOES)
    turma_col = find_column(df, COL_TURMA_OPCOES)
    nome_col = find_column(df, COL_NOME_OPCOES)

    print("[INFO] Gerando/validando logins...")
    df, login_col = gerar_logins(
        df, regional_col, escola_col, turma_col, nome_col, sigla_escola_override=SIGLA_ESCOLA_OVERRIDE,
    )

    print(f"[INFO] Salvando arquivo com logins (auditoria): {ARQ_COM_LOGINS.name}")
    df.to_excel(ARQ_COM_LOGINS, index=False)

    # ---- Passo 2+3: montar e enviar para a API (turma + gestor juntos) ----
    print("\n[INFO] Montando jogadores (turma + gestor)...")
    jogadores = montar_jogadores(df, login_col, nome_col, turma_col)
    print(f"[OK] {len(jogadores)} jogadores prontos para envio.")

    if not jogadores:
        print("[INFO] Nenhum jogador para enviar. Encerrando.")
        return

    if SOMENTE_SIMULAR:
        print("\n" + "=" * 60)
        print("[SIMULACAO] SOMENTE_SIMULAR = True -- nada foi enviado a API.")
        print(f"             Total que seria enviado: {len(jogadores)}")
        print("             Amostra dos 3 primeiros:")
        for p in jogadores[:3]:
            print(f"               {p.to_dict()}")
        print("=" * 60)
        print("[INFO] Confira a amostra acima e, se estiver correta, mude "
              "SOMENTE_SIMULAR para False e rode de novo.")
        return

    service = PlayerService()
    total_criados, total_existentes, total_falhas = 0, 0, 0

    for indice, lote in enumerate(dividir_em_lotes(jogadores), start=1):
        print(f"\n[INFO] Enviando lote {indice} ({len(lote)} alunos)...")
        try:
            resultado = service.criar_jogadores_em_lote(lote)
        except Exception as erro:
            print(f"[ERRO] Falha no lote {indice}: {erro}")
            total_falhas += len(lote)
            continue

        ids = resultado.get("ids", resultado) if isinstance(resultado, dict) else resultado
        if isinstance(ids, list):
            criados = sum(1 for i in ids if isinstance(i, (int, float)) and i > 0)
            existentes = sum(1 for i in ids if isinstance(i, (int, float)) and i < 0)
            total_criados += criados
            total_existentes += existentes
            print(f"[OK] Criados: {criados} | Ja existentes: {existentes}")
        else:
            print("[INFO] Resultado bruto retornado pela API:", resultado)

    print()
    print("=" * 60)
    print("[OK] Processo finalizado.")
    print(f"     Total criados agora: {total_criados}")
    print(f"     Total ja existentes: {total_existentes}")
    print(f"     Total com falha de envio: {total_falhas}")
    print("=" * 60)
    print("[INFO] Va na plataforma e confira alguns alunos: turma e gestor "
          "devem aparecer vinculados.")


if __name__ == "__main__":
    main()
