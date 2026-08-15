"""
config.py

Carrega e centraliza a configuração do sistema (chave de API, URL base,
timeout), lida de variáveis de ambiente. Usa python-dotenv para permitir
um arquivo .env local em ambiente de desenvolvimento.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()  # carrega o .env (se existir) para as variáveis de ambiente do processo


@dataclass(frozen=True)
class LudosConfig:
    """Configuração imutável usada pelo LudosAPIClient."""

    api_key: str
    base_url: str
    timeout: int = 30

    @classmethod
    def from_env(
        cls,
        api_key_env_var: str = "LUDOS_API_KEY",
        base_url_env_var: str = "LUDOS_API_BASE_URL",
        timeout_env_var: str = "LUDOS_API_TIMEOUT",
    ) -> "LudosConfig":
        """Constrói a configuração a partir de variáveis de ambiente (ou do .env)."""
        api_key = os.getenv(api_key_env_var)
        base_url = os.getenv(base_url_env_var)
        timeout = int(os.getenv(timeout_env_var, "30"))

        faltando = []
        if not api_key:
            faltando.append(api_key_env_var)
        if not base_url:
            faltando.append(base_url_env_var)

        if faltando:
            raise EnvironmentError(
                "Variável(is) de ambiente ausente(s): "
                f"{', '.join(faltando)}. Configure no .env (copie o .env.example) "
                "ou defina no ambiente do sistema."
            )

        return cls(api_key=api_key, base_url=base_url.rstrip("/"), timeout=timeout)
