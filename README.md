# sistema_cadastro

Sistema único de cadastro para a Ludos: gera login, cadastra o aluno e já
vincula à turma e ao gestor — tudo numa chamada de API. Substitui o fluxo
manual antigo.

## De onde veio cada parte

| Script antigo (manual)              | Onde foi parar agora                                   |
|--------------------------------------|-----------------------------------------------------------|
| `criacao_logins.py`                    | `gerador_login.py` (mesmo algoritmo, agora reutilizável) |
| `atribuicao_usuarios_plataforma.py`    | `cadastrar_turma.py` (via API, não gera mais planilha)   |
| `atribuicao_gestores_turmas.py`        | `cadastrar_turma.py` (mesma chamada de criação)          |

## Estrutura

```
sistema_cadastro/
├── .env.example
├── .gitignore
├── requirements.txt
├── config.py              # lê LUDOS_API_KEY / LUDOS_API_BASE_URL do .env
├── exceptions.py          # LudosAPIError
├── models.py              # PlayerCreateData
├── client.py               # LudosAPIClient — 1 método por endpoint da API
├── player_service.py       # PlayerService — CRUD + grupo_do_gestor()
├── gerador_login.py         # geração/dedup de login (ex-criacao_logins.py)
├── cadastrar_turma.py        # <<< SCRIPT QUE VOCÊ RODA
└── tests/
    └── test_player_service.py
```

## Como usar

1. `pip install -r requirements.txt`
2. Copie `.env.example` para `.env` e preencha `LUDOS_API_KEY` e `LUDOS_API_BASE_URL`
3. Abra `cadastrar_turma.py` e edite o bloco `CONFIGURACAO EDITAVEL`:
   `NOME_BASE`, `CODIGOS_POR_TURMA`, `GESTORES_POR_TURMA`
4. Coloque a planilha bruta de alunos (`<NOME_BASE>.xlsx`) na mesma pasta
5. Rode com `SOMENTE_SIMULAR = True` (padrão) e confira a amostra impressa
6. Se estiver tudo certo, mude para `SOMENTE_SIMULAR = False` e rode de novo

```
python cadastrar_turma.py
```

O script sempre salva `<NOME_BASE>_com_logins.xlsx` (mesmo nome/formato de
antes) como registro de auditoria — mesmo indo direto pra API.

## Pontos de atenção

- **`ENVIAR_EMAIL_NA_CRIACAO = False`** por padrão: como `EMAIL_PADRAO` é
  uma caixa compartilhada entre todos os alunos, deixar `True` manda um
  e-mail por aluno cadastrado pra essa mesma caixa.
- **Vínculo de gestor via grupo (`GESTOR_xxx`)**: a documentação da API
  que temos não tem endpoint dedicado de "assign manager" — o código do
  grupo é sanitizado automaticamente (sem acento/pontuação), mesmo se
  `GESTORES_POR_TURMA` usar e-mail. **Teste com 2-3 alunos e confira na
  plataforma** se o vínculo aparece igual ao da importação manual antiga.
- A API não tem "listar jogadores por grupo" — consultas tipo "todos os
  alunos do gestor X" precisam ser resolvidas na sua base local.

## Rodar os testes

```
pip install pytest
pytest -v
```

## API + banco de dados (`app/`)

Além do script `cadastrar_turma.py` (importação avulsa via planilha), o
projeto agora tem uma segunda camada em `app/`: uma API assíncrona
(FastAPI + SQLAlchemy + PostgreSQL) que mantém um cadastro persistente de
**Usuários** (nunca "clientes"), vinculados a **Turma** e **Professor**, com
suporte a **CVP**/**SEEDF**, e sincroniza esse cadastro com a Ludos Pro em
lote — incluindo o fallback automático de vinculação quando o usuário já
existe na Ludos.

```
app/
├── core/config.py                       # Settings (DB + Ludos), via .env
├── db/                                   # engine/sessão async, base declarativa, bootstrap de schema
├── models/                               # Usuario, Turma, Professor, LogIntegracaoLudos (SQLAlchemy, UUID)
├── schemas/                              # Pydantic dos models locais
├── integrations/ludos/                   # client.py (httpx async), schemas.py (contrato da API), exceptions.py
├── repositories/                         # acesso a dados (Protocol + implementação SQLAlchemy)
├── services/usuario_integracao_service.py # orquestração: criar em lote + fallback de vínculo + log
└── api/                                   # FastAPI: main.py, routers/usuarios.py
```

### Formato do login (por contexto)

`gerador_login.py` gera o login automaticamente, e o formato depende do `CONTEXTO`:

- **SEEDF**: `Regional+Escola+Turma+PrimeiroNome+ÚltimoSobrenome`, maiúsculo,
  sem separador (ex.: `01INCRA08KJOAOSANTOS`). Usa as colunas Regional,
  Escola e Turma da planilha (`gerar_logins`).
- **CVP**: `cvpDDMMAA.primeironome.ultimosobrenome`, minúsculo, separado
  por ponto (ex.: `cvp100200.joao.silva`), a partir da **data de
  nascimento** do aluno (`gerar_logins_cvp`) — a planilha precisa ter uma
  coluna de nascimento (`COL_NASCIMENTO_OPCOES` em `importar_planilha.py`),
  não usa Regional/Escola.

Os dois formatos têm o mesmo fallback em caso de login duplicado: tenta o
penúltimo sobrenome, depois o nome completo limpo, e só por último
acrescenta um número.

### Importação em lote por planilha (`importar_planilha.py`)

Ponte entre o fluxo antigo (Excel) e o banco: lê a planilha, gera login
(reaproveitando `gerador_login.py`), grava Professor/Turma/Usuario no
Postgres de forma idempotente e só então sincroniza com a Ludos via
`UsuarioIntegracaoService` — diferente do `cadastrar_turma.py`, que manda
direto pra Ludos sem nenhum rastro local.

Como a planilha não tem coluna de CVP/SEEDF, o contexto é fixo por
execução (`CONTEXTO` no topo do arquivo) — rode uma vez por instituição
se a mesma planilha misturar turmas dos dois tipos.

```
python importar_planilha.py     # com SOMENTE_SIMULAR=True (padrão): só grava no banco
```

### Como rodar

```
pip install -r requirements.txt
docker compose up -d          # sobe um PostgreSQL local
cp .env.example .env          # preencha LUDOS_API_KEY, LUDOS_API_BASE_URL, DATABASE_URL
python -m app.db.init_db      # cria as tabelas (uso em desenvolvimento; em produção prefira Alembic)
uvicorn app.api.main:app --reload
```

- `POST /usuarios` cadastra um Usuário localmente (status `PENDENTE`).
- `POST /usuarios/turmas/{turma_id}/sincronizar` envia à Ludos todos os
  Usuários pendentes da turma: cria os novos e, para quem já existir na
  Ludos (`idPlayer` negativo na resposta), vincula à turma nova via
  `/player/add-player-group`, mapeando a resposta pelo campo `index`.
- Toda chamada à Ludos (sucesso ou erro) é registrada em
  `logs_integracao_ludos` (colunas `request_payload`/`response_payload`
  em JSONB), incluindo retornos como `"group not found"` por item do lote.

```
pytest -v      # inclui tests/test_usuario_integracao_service.py (sem rede nem banco)
```

### Contratos confirmados na documentação oficial (saldo.ludos.pro/doc)

`/player/create`, `/player/add-player-group` e `/player/assign-players-manager`
já foram conferidos campo a campo contra a documentação real da Ludos e
batem com o que está implementado em `app/integrations/ludos/`. Só
`/group/unassign-players-manager` segue sem uso (contrato não conferido).

### Contrato de `/player/add-player-group` (confirmado na documentação oficial)

O payload correto, confirmado em saldo.ludos.pro/doc, é
`{"users": [{"txLogin": ..., "txGroupCode": ...}]}` — igual ao que o
`client.py`/`player_service.py` antigos já usavam. O
`app/integrations/ludos/client.py` foi ajustado para esse mesmo formato
(a primeira versão dele usava um array solto de `{"login", "groupCode"}`,
que estava incorreto).

### `/player/assign-players-manager` — vínculo nativo de gestor

A documentação também expõe `POST /player/assign-players-manager`
(`{"managerLogin": ..., "playerLogins": [...]}`, resposta `204` sem corpo)
— um jeito nativo da Ludos de vincular um gestor a jogadores, diferente do
truque `GESTOR_xxx` como grupo usado no `player_service.py` antigo. Já
está integrado: depois de criar/vincular os usuários à turma, o
`UsuarioIntegracaoService` agrupa por `Professor.login` e chama esse
endpoint para cada grupo, registrando o resultado em
`logs_integracao_ludos` igual aos outros dois endpoints. Falha aqui não
desfaz o status de criação do usuário — fica registrada separadamente em
`ResultadoSincronizacao.falhas_vinculo_gestor` e `Usuario.gestor_vinculado_em`
continua `null`.

`POST /group/unassign-players-manager` também existe na documentação, mas
seu contrato de request não foi confirmado ainda — não foi implementado
para evitar repetir o erro do `/add-player-group` (chutar o formato sem
checar a doc).

**Atenção a quem já rodou `python -m app.db.init_db` antes desta mudança:**
os models ganharam colunas novas (`professores.login`,
`usuarios.gestor_vinculado_em`). Sem Alembic configurado, é preciso
recriar as tabelas (`DROP TABLE`/`init_db.py` de novo) ou rodar
`ALTER TABLE` manualmente para essas duas colunas.
