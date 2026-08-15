"""
app/models/enums.py

Enums de domínio compartilhados pelos models e pelos schemas Pydantic.
"""

from __future__ import annotations

import enum


class ContextoInstitucional(str, enum.Enum):
    """Identifica se o Usuário/Turma pertence ao CVP ou à SEEDF."""

    CVP = "CVP"
    SEEDF = "SEEDF"


class StatusIntegracaoLudos(str, enum.Enum):
    """Situação da integração de um Usuário com a plataforma Ludos Pro."""

    PENDENTE = "PENDENTE"
    CRIADO = "CRIADO"
    JA_EXISTIA_VINCULADO = "JA_EXISTIA_VINCULADO"
    FALHA = "FALHA"
