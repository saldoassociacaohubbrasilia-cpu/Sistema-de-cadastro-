"""
app/models/professor.py

Entidade Professor. Todo Usuário e toda Turma precisam estar vinculados a
um Professor (regra de negócio do cadastro local).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.turma import Turma
    from app.models.usuario import Usuario


class Professor(Base):
    __tablename__ = "professores"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, index=True)
    # Login do professor NA LUDOS (managerLogin de /player/assign-players-manager).
    # Separado de `email` pelo mesmo motivo do Usuario: nem sempre coincidem.
    login: Mapped[str] = mapped_column(String(150), nullable=False, unique=True, index=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    turmas: Mapped[list["Turma"]] = relationship(back_populates="professor")
    usuarios: Mapped[list["Usuario"]] = relationship(back_populates="professor")

    def __repr__(self) -> str:  # pragma: no cover
        return f"Professor(id={self.id!r}, email={self.email!r})"
