"""
app/core/config.py

Configuração central da API (banco de dados + integração Ludos), lida de
variáveis de ambiente / .env. Segue o mesmo padrão de config.py na raiz do
projeto (dataclass congelada + `from_env`), só que carregada sob demanda
via `get_settings()` (cache), em vez de no import do módulo -- assim os
testes que não tocam em banco/Ludos não precisam de nenhuma env var.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Configuração imutável da aplicação."""

    database_url: str
    ludos_api_key: str
    ludos_api_base_url: str
    ludos_api_timeout: int = 30
    # A Ludos aceita a subscription key em dois nomes de header distintos
    # ("Ocp-Apim-Subscription-Key" ou "subscription-key") -- configurável
    # para não depender de qual ambiente/gateway está na frente da API.
    ludos_subscription_header: str = "Ocp-Apim-Subscription-Key"
    sql_echo: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        obrigatorias = {
            "DATABASE_URL": os.getenv("DATABASE_URL"),
            "LUDOS_API_KEY": os.getenv("LUDOS_API_KEY"),
            "LUDOS_API_BASE_URL": os.getenv("LUDOS_API_BASE_URL"),
        }
        faltando = [nome for nome, valor in obrigatorias.items() if not valor]
        if faltando:
            raise EnvironmentError(
                "Variável(is) de ambiente ausente(s): "
                f"{', '.join(faltando)}. Configure no .env (copie o .env.example) "
                "ou defina no ambiente do sistema."
            )

        return cls(
            database_url=obrigatorias["DATABASE_URL"],  # type: ignore[arg-type]
            ludos_api_key=obrigatorias["LUDOS_API_KEY"],  # type: ignore[arg-type]
            ludos_api_base_url=obrigatorias["LUDOS_API_BASE_URL"].rstrip("/"),  # type: ignore[union-attr]
            ludos_api_timeout=int(os.getenv("LUDOS_API_TIMEOUT", "30")),
            ludos_subscription_header=os.getenv(
                "LUDOS_SUBSCRIPTION_HEADER", "Ocp-Apim-Subscription-Key"
            ),
            sql_echo=os.getenv("SQL_ECHO", "false").strip().lower() == "true",
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()
