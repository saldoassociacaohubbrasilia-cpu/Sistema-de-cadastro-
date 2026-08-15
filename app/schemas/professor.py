from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr


class ProfessorBase(BaseModel):
    nome: str
    email: EmailStr
    login: str


class ProfessorCreate(ProfessorBase):
    pass


class ProfessorRead(ProfessorBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    criado_em: datetime
