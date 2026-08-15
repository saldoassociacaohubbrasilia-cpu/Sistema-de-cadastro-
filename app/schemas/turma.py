from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import ContextoInstitucional


class TurmaBase(BaseModel):
    codigo: str
    nome: str
    contexto: ContextoInstitucional


class TurmaCreate(TurmaBase):
    professor_id: uuid.UUID


class TurmaRead(TurmaBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    professor_id: uuid.UUID
    criado_em: datetime
