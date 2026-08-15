"""
app/db/base.py

Base declarativa do SQLAlchemy 2.0. Fica isolada num módulo próprio (sem
nenhum model importado aqui) para evitar import circular entre os models.
"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
