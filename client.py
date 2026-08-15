"""
client.py

Cliente de baixo nível para a API da plataforma Ludos.

Cada método público corresponde a exatamente UM endpoint documentado —
sem nenhuma regra de negócio aqui (isso fica em player_service.py). Essa
separação existe para que, se a Ludos mudar/adicionar uma rota, a mudança
fique isolada neste arquivo, sem mexer na camada de CRUD.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Union

import requests

from config import LudosConfig
from exceptions import LudosAPIError
from models import PlayerCreateData

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


class LudosAPIClient:
    """Wrapper HTTP fino sobre a API da Ludos."""

    def __init__(self, config: Optional[LudosConfig] = None) -> None:
        # Se nenhuma config for injetada, monta a partir do ambiente/.env.
        # Passar `config` explicitamente é útil em testes (injeção de dependência).
        self.config = config or LudosConfig.from_env()

        self.session = requests.Session()
        self.session.headers.update(
            {
                "Ocp-Apim-Subscription-Key": self.config.api_key,
                "Content-Type": "application/json",
            }
        )

    # ------------------------------------------------------------------
    # Núcleo interno de requisições
    # ------------------------------------------------------------------
    def _request(
        self,
        method: str,
        endpoint: str,
        json_body: Optional[Union[Dict[str, Any], List[Any]]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        url = f"{self.config.base_url}{endpoint}"
        response: Optional[requests.Response] = None
        try:
            response = self.session.request(
                method=method,
                url=url,
                json=json_body,
                params=params,
                timeout=self.config.timeout,
            )
            response.raise_for_status()
        except requests.exceptions.HTTPError as http_err:
            detail: Any = None
            if response is not None:
                try:
                    detail = response.json()
                except ValueError:
                    detail = response.text
            logger.error("Erro HTTP em %s %s: %s", method, url, http_err)
            raise LudosAPIError(
                f"Erro HTTP ao chamar {endpoint}",
                status_code=response.status_code if response is not None else None,
                payload=detail,
            ) from http_err
        except requests.exceptions.RequestException as req_err:
            logger.error("Falha de conexão em %s %s: %s", method, url, req_err)
            raise LudosAPIError(f"Falha de conexão ao chamar {endpoint}: {req_err}") from req_err

        if response.content:
            try:
                return response.json()
            except ValueError:
                return response.text
        return None

    # ------------------------------------------------------------------
    # 1. POST /player/create
    # ------------------------------------------------------------------
    def create_players(self, players: List[PlayerCreateData]) -> Any:
        """Cria até 500 jogadores numa única chamada."""
        body = {"players": [p.to_dict() for p in players]}
        return self._request("POST", "/player/create", json_body=body)

    # ------------------------------------------------------------------
    # 2/3. POST /player/add-player-group  |  /player/remove-player-group
    # ------------------------------------------------------------------
    def add_player_to_group(self, logins: List[str], group_code: str) -> Any:
        body = {"users": [{"txLogin": login, "txGroupCode": group_code} for login in logins]}
        return self._request("POST", "/player/add-player-group", json_body=body)

    def remove_player_from_group(self, logins: List[str], group_code: str) -> Any:
        body = {"players": [{"txLogin": login, "txGroupCode": group_code} for login in logins]}
        return self._request("POST", "/player/remove-player-group", json_body=body)

    # ------------------------------------------------------------------
    # 4. POST /player/block-player
    # ------------------------------------------------------------------
    def set_players_blocked_status(self, logins: List[str], is_blocked: bool) -> Any:
        body = {"players": [{"txLogin": login, "isBlocked": is_blocked} for login in logins]}
        return self._request("POST", "/player/block-player", json_body=body)

    # ------------------------------------------------------------------
    # 5. POST /player/remove
    # ------------------------------------------------------------------
    def remove_players(self, logins: List[str]) -> Any:
        return self._request("POST", "/player/remove", json_body=logins)

    # ------------------------------------------------------------------
    # 6. POST /player/update-login
    # ------------------------------------------------------------------
    def update_login(self, current_login: str, new_login: str) -> Any:
        body = {"CurrentLogin": current_login, "NewLogin": new_login}
        return self._request("POST", "/player/update-login", json_body=body)

    # ------------------------------------------------------------------
    # 7. POST /player/wallet
    # ------------------------------------------------------------------
    def get_wallet(self, login: str, year: int, month: int, day: int, number_of_days: int = 90) -> Any:
        if number_of_days > 90:
            raise ValueError("O período máximo permitido pela API da Ludos é de 90 dias.")
        body = [
            {
                "login": login,
                "year": year,
                "month": month,
                "day": day,
                "numberOfdays": number_of_days,
            }
        ]
        return self._request("POST", "/player/wallet", json_body=body)

    # ------------------------------------------------------------------
    # 8. GET /player/get
    # ------------------------------------------------------------------
    def get_player(self, player_id: Optional[int] = None, login: Optional[str] = None) -> Dict[str, Any]:
        if player_id is None and login is None:
            raise ValueError("Informe 'player_id' ou 'login' para buscar o jogador.")
        params: Dict[str, Any] = {}
        if player_id is not None:
            params["playerId"] = player_id
        if login is not None:
            params["login"] = login
        return self._request("GET", "/player/get", params=params)
