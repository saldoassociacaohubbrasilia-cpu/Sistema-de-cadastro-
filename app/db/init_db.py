"""
app/db/init_db.py

Bootstrap simples de schema para desenvolvimento local:

    python -m app.db.init_db

Cria as tabelas diretamente a partir dos models (`Base.metadata.create_all`).
Em produção, prefira gerenciar o schema com Alembic (migrations versionadas)
em vez deste script -- ele existe só para facilitar rodar o projeto localmente
sem configurar Alembic de imediato.
"""

from __future__ import annotations

import asyncio

from app.db.base import Base
from app.db.session import get_engine
from app.models import (  # noqa: F401  (garante que os models sejam registrados)
    LogIntegracaoLudos,
    Professor,
    Turma,
    Usuario,
)


async def criar_tabelas() -> None:
    engine = get_engine()
    async with engine.begin() as conexao:
        await conexao.run_sync(Base.metadata.create_all)


if __name__ == "__main__":
    asyncio.run(criar_tabelas())
    print("[OK] Tabelas criadas/atualizadas com sucesso.")
