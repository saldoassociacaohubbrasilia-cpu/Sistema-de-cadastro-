"""
tests/test_player_service.py

Testes de fumaça do PlayerService, usando um LudosAPIClient mockado
(nenhuma chamada de rede real é feita). Rode com:

    pytest -v

a partir da raiz do projeto (ou "python -m pytest -v" se preferir não
depender do pytest estar no PATH).
"""

import os
import sys
from unittest.mock import MagicMock

# Garante que a raiz do projeto está no sys.path ao rodar os testes
# diretamente desta pasta.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from player_service import PlayerService  # noqa: E402


def _client_mock() -> MagicMock:
    return MagicMock()


def test_criar_jogador_inclui_turma_e_gestor():
    client = _client_mock()
    client.create_players.return_value = {"ids": [101]}
    service = PlayerService(client=client)

    resultado = service.criar_jogador(
        login="aluno.teste",
        email="a@b.com",
        nome="Aluno Teste",
        apelido="AT",
        codigo_turma="TURMA_A",
        login_gestor="joao.silva",
    )

    assert resultado == {"ids": [101]}
    (jogadores_enviados,), _ = client.create_players.call_args
    payload = jogadores_enviados[0].to_dict()
    assert payload["txGroupCode"] == ["TURMA_A", "GESTOR_JOAOSILVA"]


def test_buscar_jogador_repassa_login():
    client = _client_mock()
    client.get_player.return_value = {"txLogin": "aluno.teste", "status": "Ativo"}
    service = PlayerService(client=client)

    dados = service.buscar_jogador(login="aluno.teste")

    assert dados["status"] == "Ativo"
    client.get_player.assert_called_once_with(player_id=None, login="aluno.teste")


def test_vincular_a_gestor_usa_convencao_de_grupo():
    client = _client_mock()
    service = PlayerService(client=client)

    service.vincular_a_gestor("aluno.teste", "maria.gestora")

    client.add_player_to_group.assert_called_once_with(["aluno.teste"], "GESTOR_MARIAGESTORA")


def test_grupo_do_gestor_sanitiza_email():
    # E-mails são o formato real usado em GESTORES_POR_TURMA nos scripts
    # originais — o código de grupo não pode ter "@" nem "."
    assert PlayerService.grupo_do_gestor("maxweloliverxs686@gmail.com") == "GESTOR_MAXWELOLIVERXS686GMAILCOM"
    assert PlayerService.grupo_do_gestor("joão.silva") == "GESTOR_JOAOSILVA"


def test_excluir_jogadores():
    client = _client_mock()
    client.remove_players.return_value = {"ok": True}
    service = PlayerService(client=client)

    resultado = service.excluir_jogadores(["aluno.teste"])

    assert resultado == {"ok": True}
    client.remove_players.assert_called_once_with(["aluno.teste"])


if __name__ == "__main__":
    # Permite rodar "python tests/test_player_service.py" sem pytest instalado.
    test_criar_jogador_inclui_turma_e_gestor()
    test_buscar_jogador_repassa_login()
    test_vincular_a_gestor_usa_convencao_de_grupo()
    test_excluir_jogadores()
    print("Todos os testes passaram!")
