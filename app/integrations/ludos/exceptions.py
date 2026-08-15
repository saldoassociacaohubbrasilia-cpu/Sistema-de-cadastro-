"""
app/integrations/ludos/exceptions.py

Exceções da integração com a Ludos (equivalente assíncrono de exceptions.py
na raiz do projeto).
"""

from __future__ import annotations

from typing import Any, Optional


class LudosAPIError(Exception):
    """
    Erro de comunicação com a API da Ludos (HTTP 4xx/5xx, timeout, falha de
    conexão, resposta inesperada...). Carrega `status_code` e `payload`
    (corpo de erro devolvido pela API, quando houver) para diagnóstico e
    para alimentar o log de auditoria (JSONB) mesmo em caso de falha.
    """

    def __init__(self, message: str, *, status_code: Optional[int] = None, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload

    def __str__(self) -> str:
        base = super().__str__()
        if self.payload is not None:
            return f"{base} | Detalhe da API: {self.payload}"
        return base


class LudosBatchLimitExceededError(ValueError):
    """Lançada ao tentar enviar um lote maior que o limite de 500 registros da API da Ludos."""
