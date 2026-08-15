"""
player_service.py

Camada de CRUD "de negócio" sobre o LudosAPIClient. Enquanto client.py
espelha exatamente os endpoints da API (nomes/assinaturas em inglês,
fiéis à doc), este módulo expõe operações pensadas para o fluxo real de
uso — aluno + turma + gestor — com nomes em português.

----------------------------------------------------------------------
ESTRATÉGIA DE VÍNCULO A UM GESTOR (professor / coordenador / regional)
----------------------------------------------------------------------
A API não tem um campo do tipo `managerId` — toda a modelagem de
relacionamento passa por `txGroupCode`. Por isso, cada gestor vira um
grupo com nome previsível e "limpo" — sem acentos nem pontuação, mesmo
que o identificador de origem seja um e-mail (ex.: "joao@gmail.com" ->
"GESTOR_JOAOGMAILCOM") — incluído junto do grupo da turma na lista
`txGroupCode` do jogador. Isso funciona 100% com os endpoints
documentados.

(A alternativa de usar "custom fields", mencionada no retorno de
`/player/get`, dependeria de um endpoint de escrita que não está na
documentação fornecida — se a Ludos confirmar que ele existe, basta
adicionar um método `set_custom_field()` em client.py seguindo o mesmo
padrão dos demais.)

Limitação a ter em mente: a API não expõe "listar jogadores por grupo",
então uma consulta como "todos os alunos do gestor X" precisa ser
resolvida na sua base local (ex.: saldo_plus.db), não por aqui.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional

from client import LudosAPIClient
from models import PlayerCreateData

MANAGER_GROUP_PREFIX = "GESTOR_"


class PlayerService:
    """Fachada de CRUD para jogadores, turmas e vínculo a gestores."""

    def __init__(self, client: Optional[LudosAPIClient] = None) -> None:
        # Permite injetar um client (ex.: um mock em testes) ou usar o padrão.
        self.client = client or LudosAPIClient()

    # ============================== CREATE ==============================
    def criar_jogador(
        self,
        login: str,
        email: str,
        nome: str,
        apelido: str,
        codigo_turma: str,
        login_gestor: Optional[str] = None,
        enviar_email: bool = True,
        idioma: str = "pt-BR",
    ) -> Any:
        """Cria um jogador já vinculado à turma e, opcionalmente, a um gestor."""
        grupos = [codigo_turma]
        if login_gestor:
            grupos.append(self.grupo_do_gestor(login_gestor))

        player = PlayerCreateData(
            txLogin=login,
            txEmail=email,
            txName=nome,
            txNickName=apelido,
            txGroupCode=grupos,
            isSendEmail=enviar_email,
            txLanguage=idioma,
        )
        return self.client.create_players([player])

    def criar_jogadores_em_lote(self, jogadores: List[PlayerCreateData]) -> Any:
        """Cria até 500 jogadores de uma vez (limite da própria API da Ludos)."""
        return self.client.create_players(jogadores)

    # =============================== READ ================================
    def buscar_jogador(self, login: Optional[str] = None, player_id: Optional[int] = None) -> Dict[str, Any]:
        """Busca status, grupos e custom fields de um jogador."""
        return self.client.get_player(player_id=player_id, login=login)

    def buscar_extrato(self, login: str, year: int, month: int, day: int, dias: int = 90) -> Any:
        """Busca o extrato de moedas/pontos de um jogador (máximo 90 dias)."""
        return self.client.get_wallet(login=login, year=year, month=month, day=day, number_of_days=dias)

    # ============================== UPDATE ================================
    def atualizar_login(self, login_atual: str, novo_login: str) -> Any:
        return self.client.update_login(login_atual, novo_login)

    def vincular_a_turma(self, logins: List[str], codigo_turma: str) -> Any:
        return self.client.add_player_to_group(logins, codigo_turma)

    def desvincular_de_turma(self, logins: List[str], codigo_turma: str) -> Any:
        return self.client.remove_player_from_group(logins, codigo_turma)

    def vincular_a_gestor(self, login: str, login_gestor: str) -> Any:
        """Vincula um jogador já existente a um gestor (via grupo-gestor)."""
        return self.client.add_player_to_group([login], self.grupo_do_gestor(login_gestor))

    def desvincular_de_gestor(self, login: str, login_gestor: str) -> Any:
        return self.client.remove_player_from_group([login], self.grupo_do_gestor(login_gestor))

    def bloquear_jogadores(self, logins: List[str]) -> Any:
        return self.client.set_players_blocked_status(logins, is_blocked=True)

    def desbloquear_jogadores(self, logins: List[str]) -> Any:
        return self.client.set_players_blocked_status(logins, is_blocked=False)

    # ============================== DELETE ================================
    def excluir_jogadores(self, logins: List[str]) -> Any:
        return self.client.remove_players(logins)

    # ============================ Utilitários ==============================
    @staticmethod
    def grupo_do_gestor(identificador_gestor: str) -> str:
        """
        Constrói o código de grupo a partir de um identificador de gestor
        (login OU e-mail — na prática você usa e-mail em GESTORES_POR_TURMA).

        Remove acentos e qualquer caractere que não seja letra/número, para
        manter o código no mesmo padrão "limpo" dos códigos de turma
        (ex.: "CED01ITAPOAK") — sem isso, um e-mail como
        "joao@gmail.com" viraria "GESTOR_JOAO@GMAIL.COM", com caracteres
        que a plataforma provavelmente não aceita num código de grupo.

        Ex.: grupo_do_gestor('joao.silva')      -> 'GESTOR_JOAOSILVA'
             grupo_do_gestor('joao@gmail.com')  -> 'GESTOR_JOAOGMAILCOM'
        """
        sem_acento = "".join(
            c for c in unicodedata.normalize("NFD", str(identificador_gestor))
            if unicodedata.category(c) != "Mn"
        )
        somente_alfanumerico = re.sub(r"[^A-Za-z0-9]+", "", sem_acento).upper()
        return f"{MANAGER_GROUP_PREFIX}{somente_alfanumerico}"
