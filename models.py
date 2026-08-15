"""
models.py

Estruturas de dados (dataclasses) usadas para montar os payloads da API.
Mantê-las separadas do client facilita reaproveitar/testar a montagem do
payload sem precisar de uma sessão HTTP.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class PlayerCreateData:
    """
    Payload de um jogador a ser criado na plataforma Ludos.

    `txGroupCode` aceita múltiplos códigos de grupo simultaneamente — é
    assim que o PlayerService vincula o jogador à turma E ao grupo-gestor
    numa única chamada de criação.
    """

    txLogin: str
    txEmail: str
    txName: str
    txNickName: str
    txGroupCode: List[str] = field(default_factory=list)
    isSendEmail: bool = True
    txLanguage: str = "pt-BR"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "txLogin": self.txLogin,
            "txEmail": self.txEmail,
            "txName": self.txName,
            "txNickName": self.txNickName,
            "txGroupCode": self.txGroupCode,
            "isSendEmail": self.isSendEmail,
            "txLanguage": self.txLanguage,
        }
