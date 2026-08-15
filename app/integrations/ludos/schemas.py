"""
app/integrations/ludos/schemas.py

Schemas Pydantic que espelham EXATAMENTE o contrato da API da Ludos (nomes
de campo em camelCase/txXxx, do jeito que a API espera/devolve). Ficam
separados dos schemas de domínio (app/schemas/*) de propósito: um payload
da Ludos não é o mesmo objeto que um Usuário local, mesmo que boa parte dos
dados coincida.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class LudosPlayerCreateRequest(BaseModel):
    """Um item do array `players` enviado para POST /api3/player/create."""

    txLogin: str
    txEmail: str
    txName: str
    txNickName: str
    txGroupCode: list[str] = Field(default_factory=list)
    isSendEmail: bool = True
    txLanguage: str = "pt-BR"


class LudosPlayerCreateResult(BaseModel):
    """Um item da resposta de POST /api3/player/create."""

    idPlayer: int
    status: str

    @property
    def usuario_ja_existia(self) -> bool:
        """`idPlayer` negativo == o usuário já existia na base da Ludos."""
        return self.idPlayer < 0

    @property
    def id_player_real(self) -> int:
        """ID real do player, já resolvido (abs) independente de já existir ou não."""
        return abs(self.idPlayer)


class LudosGroupLinkRequest(BaseModel):
    """
    Um item do array `users` enviado para POST /api3/player/add-player-group.

    Confirmado na documentação oficial (saldo.ludos.pro/doc): o corpo é
    `{"users": [{"txLogin": ..., "txGroupCode": ...}]}` -- NÃO um array
    solto de `{"login": ..., "groupCode": ...}`.
    """

    txLogin: str
    txGroupCode: str


class LudosManagerAssignRequest(BaseModel):
    """Corpo de POST /api3/player/assign-players-manager (retorna 204, sem corpo, em caso de sucesso)."""

    managerLogin: str
    playerLogins: list[str]


class LudosGroupLinkResult(BaseModel):
    """Um item da resposta de POST /api3/player/add-player-group."""

    login: str
    index: int
    status: str

    @property
    def sucesso(self) -> bool:
        return self.status == "success"

    @property
    def grupo_nao_encontrado(self) -> bool:
        return self.status == "group not found"
