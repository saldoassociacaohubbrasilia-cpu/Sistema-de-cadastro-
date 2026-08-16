"""
tests/test_gerador_login.py

Testes da geracao de login no formato CVP (cvpDDMMAA.primeironome.ultimosobrenome),
com foco no ponto mais fragil: o parsing da data de nascimento em formatos
diferentes (celula de data do Excel vs texto).

Rode com:
    pytest -v
"""

from __future__ import annotations

import datetime
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from gerador_login import (  # noqa: E402
    build_login_candidates_cvp,
    formatar_data_nascimento,
    generate_unique_login_cvp,
)


def test_formatar_data_nascimento_a_partir_de_objeto_data():
    assert formatar_data_nascimento(datetime.date(2000, 2, 10)) == "100200"


def test_formatar_data_nascimento_a_partir_de_timestamp_pandas():
    assert formatar_data_nascimento(pd.Timestamp("2000-02-10")) == "100200"


def test_formatar_data_nascimento_a_partir_de_texto_dd_mm_aaaa():
    assert formatar_data_nascimento("10/02/2000") == "100200"
    assert formatar_data_nascimento("10-02-2000") == "100200"


def test_formatar_data_nascimento_ja_no_formato_ddmmaa():
    assert formatar_data_nascimento("100200") == "100200"


def test_formatar_data_nascimento_invalida_levanta_erro():
    with pytest.raises(ValueError):
        formatar_data_nascimento("nao e uma data")


def test_build_login_candidates_cvp_nome_com_dois_nomes():
    linha = pd.Series({"nascimento": "10/02/2000", "nome": "Joao Silva"})
    candidatos = build_login_candidates_cvp(linha, "nascimento", "nome")

    assert candidatos[0] == "cvp100200.joao.silva"


def test_build_login_candidates_cvp_ignora_conectivo_no_sobrenome():
    linha = pd.Series({"nascimento": "10/02/2000", "nome": "Joao da Silva Santos"})
    candidatos = build_login_candidates_cvp(linha, "nascimento", "nome")

    # "da" e ignorado -- ultimo sobrenome de verdade e "santos", nao "da"
    assert candidatos[0] == "cvp100200.joao.santos"
    # fallback de duplicidade: penultimo sobrenome ("silva")
    assert "cvp100200.joao.silva" in candidatos


def test_generate_unique_login_cvp_resolve_duplicidade_com_numeracao():
    # "Joao Silva" tem só 2 partes -- os únicos 2 candidatos gerados
    # (".joao.silva" e o fallback de nome completo ".joao.joaosilva") já
    # estão em uso, então cai na numeração sobre o último candidato.
    linha = pd.Series({"nascimento": "10/02/2000", "nome": "Joao Silva"})
    ja_usados = {"cvp100200.joao.silva", "cvp100200.joao.joaosilva"}

    login = generate_unique_login_cvp(linha, "nascimento", "nome", ja_usados)

    assert login == "cvp100200.joao.joaosilva2"
