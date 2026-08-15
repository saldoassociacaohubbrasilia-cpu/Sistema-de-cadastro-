"""
app/models/log_integracao_ludos.py

Log de auditoria de cada chamada em lote para a API da Ludos. Guarda o
request bruto e o response bruto em colunas JSONB -- é a partir daqui que
dá pra rastrear, depois do fato, por que um item específico de um lote
voltou "group not found" (ou qualquer outro status), sem depender de o
processo ainda estar rodando ou de logs de texto.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LogIntegracaoLudos(Base):
    __tablename__ = "logs_integracao_ludos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Ex.: "/api3/player/create" ou "/api3/player/add-player-group".
    endpoint: Mapped[str] = mapped_column(String(150), nullable=False, index=True)

    request_payload: Mapped[dict[str, Any] | list[Any]] = mapped_column(JSONB, nullable=False)
    response_payload: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)

    status_http: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sucesso: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    def __repr__(self) -> str:  # pragma: no cover
        return f"LogIntegracaoLudos(id={self.id!r}, endpoint={self.endpoint!r}, sucesso={self.sucesso!r})"
