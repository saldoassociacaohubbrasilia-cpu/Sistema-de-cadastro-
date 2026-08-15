"""
app/api/routers/usuarios.py

Rotas REST para o cadastro local de Usuários e para disparar a
sincronização em lote com a Ludos.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_usuario_integracao_service
from app.db.session import get_session
from app.models.usuario import Usuario
from app.repositories.usuario_repository import UsuarioRepository
from app.schemas.usuario import UsuarioCreate, UsuarioRead
from app.services.usuario_integracao_service import ResultadoSincronizacao, UsuarioIntegracaoService

router = APIRouter(prefix="/usuarios", tags=["usuarios"])


@router.post("", response_model=UsuarioRead, status_code=status.HTTP_201_CREATED)
async def cadastrar_usuario(
    dados: UsuarioCreate,
    session: AsyncSession = Depends(get_session),
) -> Usuario:
    """Cadastra o Usuário localmente (status PENDENTE), vinculado a Turma e Professor."""
    usuario = Usuario(**dados.model_dump())
    session.add(usuario)
    await session.commit()
    await session.refresh(usuario)
    return usuario


@router.post("/turmas/{turma_id}/sincronizar", response_model=ResultadoSincronizacao)
async def sincronizar_turma_com_ludos(
    turma_id: uuid.UUID,
    enviar_email: bool = True,
    session: AsyncSession = Depends(get_session),
    service: UsuarioIntegracaoService = Depends(get_usuario_integracao_service),
) -> ResultadoSincronizacao:
    """
    Envia à Ludos todos os Usuários PENDENTES da turma informada: cria os
    novos e, para quem já existir na Ludos, vincula à turma via fallback
    (add-player-group). `enviar_email=False` evita mandar e-mail de boas-
    vindas quando o e-mail cadastrado é uma caixa compartilhada.
    """
    usuarios = await UsuarioRepository(session).listar_pendentes_por_turma(turma_id)
    if not usuarios:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhum usuário pendente de integração para esta turma.",
        )
    return await service.sincronizar(usuarios, enviar_email=enviar_email)
