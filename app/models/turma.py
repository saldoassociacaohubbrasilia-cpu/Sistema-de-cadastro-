"""
app/models/turma.py

Entidade Turma. `codigo` é o identificador usado como txGroupCode na Ludos
(ex.: "CED01ITAPOAK") -- é ele, junto com `contexto`, que compõe a lista
`txGroupCode` enviada no cadastro do Usuário.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ContextoInstitucional

if TYPE_CHECKING:
    from app.models.professor import Professor
    from app.models.usuario import Usuario


class Turma(Base):
    __tablename__ = "turmas"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    codigo: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    contexto: Mapped[ContextoInstitucional] = mapped_column(
        Enum(ContextoInstitucional, name="contexto_institucional"), nullable=False
    )
    professor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("professores.id"), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    professor: Mapped["Professor"] = relationship(back_populates="turmas")
    usuarios: Mapped[list["Usuario"]] = relationship(back_populates="turma")

    def __repr__(self) -> str:  # pragma: no cover
        return f"Turma(id={self.id!r}, codigo={self.codigo!r}, contexto={self.contexto!r})"
