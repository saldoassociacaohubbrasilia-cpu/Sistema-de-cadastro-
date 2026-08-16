"""
gerador_login.py

Mesma lógica do seu criacao_logins.py original, reorganizada como módulo
reutilizável (função gerar_logins) em vez de script fixo com NOME_BASE
hardcoded. O algoritmo de geração/deduplicação de login NAO foi alterado
-- é exatamente o mesmo (prefixo Regional+Escola+Turma + nome, com
fallback de 3 níveis: sobrenome -> penúltimo sobrenome -> nome completo
limpo -> numeração).

Pode ser usado de duas formas:
  1) Importado por outro script (ex.: cadastrar_turma.py), chamando
     gerar_logins(df, ...) diretamente.
  2) Rodado sozinho (python gerador_login.py), do mesmo jeito que o
     criacao_logins.py original -- edite NOME_BASE abaixo.
"""

from __future__ import annotations

import datetime
import re
import unicodedata
from pathlib import Path
from typing import Optional

import pandas as pd

BASE_DIR = Path(__file__).parent

# =========================
# CONFIGURACAO EDITAVEL (usada so no modo standalone, python gerador_login.py)
# =========================
NOME_BASE = "NOME_DA_ESCOLA_listagem_alunos"
INPUT_FILE = BASE_DIR / f"{NOME_BASE}.xlsx"
OUTPUT_FILE = BASE_DIR / f"{NOME_BASE}_com_logins.xlsx"
IGNORAR = {"DE", "DA", "DO", "DOS", "DAS", "E"}
SIGLA_ESCOLA_OVERRIDE = ""


# =========================
# FUNCOES AUXILIARES (identicas ao criacao_logins.py original)
# =========================
def remove_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", str(text)) if unicodedata.category(c) != "Mn"
    )


def normalize_header(text: str) -> str:
    text = remove_accents(str(text)).upper().strip()
    text = re.sub(r"\s+", " ", text)
    return text


def normalize_token(text: str) -> str:
    text = remove_accents(str(text)).upper()
    text = re.sub(r"[^A-Z0-9]+", "", text)
    return text


def strip_leading_enumeration(text: str) -> str:
    value = str(text).strip()
    return re.sub(r"^\s*\d+\s*[\.\-)]?\s*", "", value).strip()


def is_empty_value(value: object) -> bool:
    if pd.isna(value):
        return True
    return str(value).strip() == ""


def load_excel_with_detected_header(path) -> pd.DataFrame:
    df = pd.read_excel(path)

    if all(str(col).startswith("Unnamed:") for col in df.columns):
        # Planilhas exportadas sem cabecalho formal costumam trazer os titulos na 1a linha.
        first_row = df.iloc[0].fillna("").astype(str).tolist()
        if any("NOME COMPLETO" in normalize_header(v) for v in first_row):
            df.columns = first_row
            df = df.iloc[1:].reset_index(drop=True)

    return df


def find_column(df: pd.DataFrame, options: list[str]) -> str:
    normalized = {normalize_header(col): col for col in df.columns}
    for option in options:
        key = normalize_header(option)
        if key in normalized:
            return normalized[key]
    raise KeyError(
        f"Nao encontrei nenhuma coluna esperada entre: {options}. "
        f"Colunas disponiveis: {list(df.columns)}"
    )


def find_existing_login_column(df: pd.DataFrame) -> Optional[str]:
    normalized = {normalize_header(col): col for col in df.columns}
    for option in ["login", "usuario", "usuário"]:
        key = normalize_header(option)
        if key in normalized:
            return normalized[key]
    return None


def clean_student_name(full_name: str) -> list[str]:
    text = strip_leading_enumeration(full_name)
    text = remove_accents(text).upper()
    text = re.sub(r"[^A-Z0-9\s]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    parts = [p for p in text.split(" ") if p and p not in IGNORAR]
    return parts


def get_login_prefix(
    row: pd.Series,
    regional_col: str,
    escola_col: str,
    turma_col: str,
    sigla_escola_override: str = "",
) -> str:
    regional = normalize_token(row.get(regional_col, ""))
    escola_origem = row.get(escola_col, "")
    escola = normalize_token(sigla_escola_override) if sigla_escola_override else normalize_token(escola_origem)
    turma = normalize_token(row.get(turma_col, ""))
    return f"{regional}{escola}{turma}"


def build_login_candidates(
    row: pd.Series,
    regional_col: str,
    escola_col: str,
    turma_col: str,
    nome_col: str,
    sigla_escola_override: str = "",
) -> list[str]:
    prefix = get_login_prefix(row, regional_col, escola_col, turma_col, sigla_escola_override)
    name_parts = clean_student_name(row.get(nome_col, ""))

    if not name_parts:
        return [prefix]

    first_name = name_parts[0]
    last_name = name_parts[-1]
    candidates = [f"{prefix}{first_name}{last_name}"]

    if len(name_parts) >= 3:
        penultimate_last_name = name_parts[-2]
        candidates.append(f"{prefix}{first_name}{penultimate_last_name}")

    full_clean_name = "".join(name_parts)
    candidates.append(f"{prefix}{full_clean_name}")

    return list(dict.fromkeys(candidates))


def generate_unique_login(
    row: pd.Series,
    regional_col: str,
    escola_col: str,
    turma_col: str,
    nome_col: str,
    used_logins: set[str],
    sigla_escola_override: str = "",
) -> str:
    candidates = build_login_candidates(row, regional_col, escola_col, turma_col, nome_col, sigla_escola_override)
    aluno = str(row.get(nome_col, "")).strip()

    for index, candidate in enumerate(candidates):
        if candidate not in used_logins:
            if index == 1:
                print(f"[INFO] Duplicidade resolvida com penultimo sobrenome: {aluno} -> {candidate}")
            elif index >= 2:
                print(f"[INFO] Duplicidade resolvida com nome limpo completo: {aluno} -> {candidate}")
            return candidate

    base_candidate = candidates[-1]
    suffix = 2
    while f"{base_candidate}{suffix}" in used_logins:
        suffix += 1

    unique_candidate = f"{base_candidate}{suffix}"
    print(f"[INFO] Duplicidade persistente resolvida com numeracao: {aluno} -> {unique_candidate}")
    return unique_candidate


def fill_missing_logins(
    df: pd.DataFrame,
    login_col: str,
    mask_sem_login: pd.Series,
    regional_col: str,
    escola_col: str,
    turma_col: str,
    nome_col: str,
    sigla_escola_override: str = "",
) -> None:
    used_logins = {
        str(login).strip()
        for login in df.loc[~mask_sem_login, login_col]
        if not is_empty_value(login)
    }

    for index in df.index[mask_sem_login]:
        login = generate_unique_login(
            df.loc[index], regional_col, escola_col, turma_col, nome_col, used_logins, sigla_escola_override,
        )
        df.at[index, login_col] = login
        used_logins.add(login)


# =========================
# LOGIN NO FORMATO CVP (cvpDDMMAA.primeironome.ultimosobrenome)
# =========================
def formatar_data_nascimento(valor: object) -> str:
    """
    Formata uma data de nascimento como DDMMAA (6 dígitos) -- usado no
    login do CVP (ex.: 10/02/2000 -> "100200"). Aceita tanto uma data já
    reconhecida pelo pandas/Excel (célula de data, que vira datetime)
    quanto texto no formato DD/MM/AAAA, DD-MM-AAAA ou já DDMMAA.
    """
    if isinstance(valor, datetime.date):
        return valor.strftime("%d%m%y")

    numeros = re.sub(r"[^0-9]", "", str(valor))

    if len(numeros) == 8:  # DDMMAAAA -> DDMM + 2 últimos dígitos do ano
        return numeros[:4] + numeros[-2:]
    if len(numeros) == 6:  # já está em DDMMAA
        return numeros

    raise ValueError(
        f"Não consegui reconhecer a data de nascimento: {valor!r} -- "
        "use o formato DD/MM/AAAA na planilha."
    )


def build_login_candidates_cvp(row: pd.Series, nascimento_col: str, nome_col: str) -> list[str]:
    """
    Monta os candidatos de login no formato do CVP:
    cvp{DDMMAA}.{primeiro_nome}.{ultimo_sobrenome} (ex.: cvp100200.joao.silva),
    com o mesmo fallback de duplicidade do SEEDF (penúltimo sobrenome ->
    nome completo limpo), só que em minúsculo e separado por ponto.
    """
    nascimento = formatar_data_nascimento(row.get(nascimento_col, ""))
    name_parts = clean_student_name(row.get(nome_col, ""))

    if not name_parts:
        return [f"cvp{nascimento}"]

    primeiro_nome = name_parts[0].lower()
    ultimo_sobrenome = name_parts[-1].lower()
    candidates = [f"cvp{nascimento}.{primeiro_nome}.{ultimo_sobrenome}"]

    if len(name_parts) >= 3:
        penultimo_sobrenome = name_parts[-2].lower()
        candidates.append(f"cvp{nascimento}.{primeiro_nome}.{penultimo_sobrenome}")

    nome_completo = "".join(name_parts).lower()
    candidates.append(f"cvp{nascimento}.{primeiro_nome}.{nome_completo}")

    return list(dict.fromkeys(candidates))


def generate_unique_login_cvp(
    row: pd.Series,
    nascimento_col: str,
    nome_col: str,
    used_logins: set[str],
) -> str:
    candidates = build_login_candidates_cvp(row, nascimento_col, nome_col)
    aluno = str(row.get(nome_col, "")).strip()

    for index, candidate in enumerate(candidates):
        if candidate not in used_logins:
            if index == 1:
                print(f"[INFO] Duplicidade resolvida com penultimo sobrenome: {aluno} -> {candidate}")
            elif index >= 2:
                print(f"[INFO] Duplicidade resolvida com nome completo: {aluno} -> {candidate}")
            return candidate

    base_candidate = candidates[-1]
    suffix = 2
    while f"{base_candidate}{suffix}" in used_logins:
        suffix += 1

    unique_candidate = f"{base_candidate}{suffix}"
    print(f"[INFO] Duplicidade persistente resolvida com numeracao: {aluno} -> {unique_candidate}")
    return unique_candidate


def fill_missing_logins_cvp(
    df: pd.DataFrame,
    login_col: str,
    mask_sem_login: pd.Series,
    nascimento_col: str,
    nome_col: str,
) -> None:
    used_logins = {
        str(login).strip()
        for login in df.loc[~mask_sem_login, login_col]
        if not is_empty_value(login)
    }

    for index in df.index[mask_sem_login]:
        login = generate_unique_login_cvp(df.loc[index], nascimento_col, nome_col, used_logins)
        df.at[index, login_col] = login
        used_logins.add(login)


def ensure_login_column_as_text(df: pd.DataFrame, login_col: str) -> None:
    df[login_col] = df[login_col].where(~df[login_col].isna(), "")
    df[login_col] = df[login_col].astype("string")


def report_duplicate_logins(df: pd.DataFrame, login_col: str = "login") -> None:
    counts = df[login_col].value_counts(dropna=False)
    duplicates = counts[counts > 1]

    if duplicates.empty:
        print("Duplicidade de logins: nenhuma duplicidade encontrada.")
        return

    print(f"Duplicidade de logins: {len(duplicates)} login(s) repetido(s).")
    for login, total in duplicates.items():
        print(f"- {login}: {total} ocorrencias")


# =========================
# FUNCAO PRINCIPAL REUTILIZAVEL
# =========================
def gerar_logins(
    df: pd.DataFrame,
    regional_col: str,
    escola_col: str,
    turma_col: str,
    nome_col: str,
    login_col: Optional[str] = None,
    sigla_escola_override: str = "",
) -> tuple[pd.DataFrame, str]:
    """
    Preenche a coluna de login, criando-a se nao existir. Preserva logins
    ja preenchidos e so gera os que estiverem vazios (mesmo comportamento
    do criacao_logins.py original).

    Retorna (df_atualizado, nome_da_coluna_de_login).
    """
    df = df.copy()
    df[nome_col] = df[nome_col].apply(strip_leading_enumeration)

    if login_col is None:
        login_col_existente = find_existing_login_column(df)
        if login_col_existente is None:
            print("[INFO] Nenhuma coluna de login encontrada. Sera criada a coluna 'login'.")
            df["login"] = pd.Series("", index=df.index, dtype="string")
            login_col = "login"
        else:
            print(f"[INFO] Coluna de login existente encontrada: {login_col_existente}")
            login_col = login_col_existente

    ensure_login_column_as_text(df, login_col)

    mask_sem_login = df[login_col].apply(is_empty_value)
    print(f"[INFO] Linhas sem login: {mask_sem_login.sum()}")
    print(f"[INFO] Linhas com login ja preenchido: {(~mask_sem_login).sum()}")

    fill_missing_logins(
        df, login_col, mask_sem_login, regional_col, escola_col, turma_col, nome_col, sigla_escola_override,
    )

    report_duplicate_logins(df, login_col)
    return df, login_col


def gerar_logins_cvp(
    df: pd.DataFrame,
    nascimento_col: str,
    nome_col: str,
    login_col: Optional[str] = None,
) -> tuple[pd.DataFrame, str]:
    """
    Mesmo papel de gerar_logins(), mas no formato do CVP:
    cvp{DDMMAA}.{primeiro_nome}.{ultimo_sobrenome} (ex.: cvp100200.joao.silva),
    a partir da data de nascimento em vez de Regional+Escola+Turma.

    Retorna (df_atualizado, nome_da_coluna_de_login).
    """
    df = df.copy()
    df[nome_col] = df[nome_col].apply(strip_leading_enumeration)

    if login_col is None:
        login_col_existente = find_existing_login_column(df)
        if login_col_existente is None:
            print("[INFO] Nenhuma coluna de login encontrada. Sera criada a coluna 'login'.")
            df["login"] = pd.Series("", index=df.index, dtype="string")
            login_col = "login"
        else:
            print(f"[INFO] Coluna de login existente encontrada: {login_col_existente}")
            login_col = login_col_existente

    ensure_login_column_as_text(df, login_col)

    mask_sem_login = df[login_col].apply(is_empty_value)
    print(f"[INFO] Linhas sem login: {mask_sem_login.sum()}")
    print(f"[INFO] Linhas com login ja preenchido: {(~mask_sem_login).sum()}")

    fill_missing_logins_cvp(df, login_col, mask_sem_login, nascimento_col, nome_col)

    report_duplicate_logins(df, login_col)
    return df, login_col


# =========================
# USO STANDALONE (equivalente ao criacao_logins.py original)
# =========================
def main() -> None:
    print("[INFO] Iniciando geracao de logins...")
    print(f"[INFO] Lendo arquivo de entrada: {INPUT_FILE}")
    df = load_excel_with_detected_header(INPUT_FILE)
    print(f"[INFO] Total de linhas carregadas: {len(df)}")

    print("[INFO] Identificando colunas da planilha...")
    regional_col = find_column(df, ["Regional"])
    turma_col = find_column(df, ["Turma"])
    nome_col = find_column(df, ["Nome completo do(a) aluno(a)", "Nome completo do aluno"])
    escola_col = find_column(df, ["Codigo Escola", "Nome da Escola", "Sigla da Escola", "Escola"])
    print("[INFO] Colunas identificadas com sucesso.")

    df, login_col = gerar_logins(
        df, regional_col, escola_col, turma_col, nome_col, sigla_escola_override=SIGLA_ESCOLA_OVERRIDE,
    )

    print(f"[INFO] Salvando arquivo de saida: {OUTPUT_FILE}")
    df.to_excel(OUTPUT_FILE, index=False)
    print("[INFO] Processo finalizado.")
    print(f"Arquivo gerado com sucesso: {OUTPUT_FILE}")
    print("Colunas identificadas:")
    print(f"- Regional: {regional_col}")
    print(f"- Escola/Codigo: {escola_col}")
    print(f"- Turma: {turma_col}")
    print(f"- Nome aluno: {nome_col}")
    print(f"- Coluna de login usada: {login_col}")


if __name__ == "__main__":
    main()
