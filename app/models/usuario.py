"""
app/models/usuario.py

Entidade Usuário (estudante). Nomenclatura "Usuário" é obrigatória em todo
o sistema -- este model, e não "Cliente", é a fonte da verdade local antes
de qualquer integração com a Ludos.

`contexto` é mantido diretamente no Usuário (e não só herdado da Turma)
porque é um requisito de negócio explícito poder identificar/filtrar por
CVP ou SEEDF a nível de usuário, além de ser o valor usado como segundo
item de `txGroupCode` no cadastro na Ludos.

`professor_id` normalmente é igual a `turma.professor_id` -- mantido como
campo próprio porque a regra de negócio exige o vínculo direto Usuário -
Professor, não apenas via Turma.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ContextoInstitucional, StatusIntegracaoLudos

if TYPE_CHECKING:
    from app.models.professor import Professor
    from app.models.turma import Turma


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, index=True)
    login: Mapped[str] = mapped_column(String(150), nullable=False, unique=True, index=True)
    apelido: Mapped[str] = mapped_column(String(100), nullable=False)
    contexto: Mapped[ContextoInstitucional] = mapped_column(
        Enum(ContextoInstitucional, name="contexto_institucional"), nullable=False
    )

    turma_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("turmas.id"), nullable=False, index=True)
    professor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("professores.id"), nullable=False, index=True)

    # Preenchidos/atualizados pela integração com a Ludos.
    id_player_ludos: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status_integracao: Mapped[StatusIntegracaoLudos] = mapped_column(
        Enum(StatusIntegracaoLudos, name="status_integracao_ludos"),
        nullable=False,
        default=StatusIntegracaoLudos.PENDENTE,
        server_default=StatusIntegracaoLudos.PENDENTE.value,
    )
    ultima_sincronizacao_em: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Preenchido quando /player/assign-players-manager vincula este usuário
    # ao Professor com sucesso -- independente de `status_integracao`, que
    # só reflete o estado de criação/vínculo à turma.
    gestor_vinculado_em: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    turma: Mapped["Turma"] = relationship(back_populates="usuarios")
    professor: Mapped["Professor"] = relationship(back_populates="usuarios")

    def __repr__(self) -> str:  # pragma: no cover
        return f"Usuario(id={self.id!r}, login={self.login!r}, status={self.status_integracao!r})"
