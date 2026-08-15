"""
exceptions.py

Exceções customizadas usadas em todo o sistema de integração com a Ludos.
"""

from __future__ import annotations

from typing import Any, Optional


class LudosAPIError(Exception):
    """
    Lançada para qualquer erro de comunicação com a API da Ludos
    (HTTP 4xx/5xx, timeout, falha de conexão, resposta inesperada, etc.).
    Carrega `status_code` e `payload` (corpo de erro da API, quando houver)
    para facilitar o diagnóstico sem precisar inspecionar o traceback.
    """

    def __init__(self, message: str, status_code: Optional[int] = None, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload

    def __str__(self) -> str:
        base = super().__str__()
        if self.payload is not None:
            return f"{base} | Detalhe da API: {self.payload}"
        return base
