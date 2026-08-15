"""
Importa todos os models para que fiquem registrados em `Base.metadata`
(usado por app/db/init_db.py e, futuramente, pelo `env.py` do Alembic) e
para que as `relationship(...)` com forward-reference em string consigam
resolver as classes umas das outras.
"""

from __future__ import annotations

from app.models.log_integracao_ludos import LogIntegracaoLudos
from app.models.professor import Professor
from app.models.turma import Turma
from app.models.usuario import Usuario

__all__ = ["Professor", "Turma", "Usuario", "LogIntegracaoLudos"]
