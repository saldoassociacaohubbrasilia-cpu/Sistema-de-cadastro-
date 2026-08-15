"""
app/db/seed_professor_turma.py

Cadastra um Professor e uma Turma diretamente no banco -- sem precisar de
endpoint REST (que este projeto não tem para essas duas entidades por
enquanto). Edite o bloco CONFIGURACAO EDITAVEL abaixo e rode:

    python -m app.db.seed_professor_turma

Professor é um conceito 100% local (a Ludos não tem essa entidade) -- não
precisa ser criado "na plataforma". Já o `codigo` da Turma precisa ser o
mesmo código de grupo (txGroupCode) que a Ludos reconhece: se a turma já
existe lá, use o mesmo código; se for nova, o próprio POST /player/create
normalmente já cria o grupo na primeira vez que alguém é cadastrado com
esse código.
"""

from __future__ import annotations

import asyncio

from app.db.session import get_session_factory
from app.models.enums import ContextoInstitucional
from app.models.professor import Professor
from app.models.turma import Turma

# =========================
# CONFIGURACAO EDITAVEL
# =========================
PROFESSOR_NOME = "Nome do Professor"
PROFESSOR_EMAIL = "professor@exemplo.com"
PROFESSOR_LOGIN = "professor@exemplo.com"  # login do professor NA LUDOS (managerLogin)

TURMA_CODIGO = "CODIGO_DA_TURMA"  # mesmo txGroupCode usado/reconhecido na Ludos
TURMA_NOME = "Nome da Turma"
TURMA_CONTEXTO = ContextoInstitucional.SEEDF  # ou ContextoInstitucional.CVP


async def seed() -> None:
    async with get_session_factory()() as session:
        professor = Professor(nome=PROFESSOR_NOME, email=PROFESSOR_EMAIL, login=PROFESSOR_LOGIN)
        session.add(professor)
        await session.flush()  # garante professor.id antes de criar a turma

        turma = Turma(
            codigo=TURMA_CODIGO,
            nome=TURMA_NOME,
            contexto=TURMA_CONTEXTO,
            professor_id=professor.id,
        )
        session.add(turma)
        await session.commit()

        print(f"[OK] Professor criado: id={professor.id}, email={professor.email}")
        print(f"[OK] Turma criada: id={turma.id}, codigo={turma.codigo}, contexto={turma.contexto.value}")


if __name__ == "__main__":
    asyncio.run(seed())
