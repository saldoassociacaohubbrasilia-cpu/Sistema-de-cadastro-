from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.enums import ContextoInstitucional, StatusIntegracaoLudos


class UsuarioBase(BaseModel):
    nome: str
    email: EmailStr
    login: str
    apelido: str
    contexto: ContextoInstitucional


class UsuarioCreate(UsuarioBase):
    turma_id: uuid.UUID
    professor_id: uuid.UUID


class UsuarioRead(UsuarioBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    turma_id: uuid.UUID
    professor_id: uuid.UUID
    id_player_ludos: Optional[int] = None
    status_integracao: StatusIntegracaoLudos
    ultima_sincronizacao_em: Optional[datetime] = None
    criado_em: datetime
