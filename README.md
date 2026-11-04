# Jira MCP Server — integração de agentes de IA com o Jira Cloud

[![ci](https://github.com/LuizPazdziora/MCP-Jira-teste-Codex/actions/workflows/ci.yml/badge.svg)](https://github.com/LuizPazdziora/MCP-Jira-teste-Codex/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![MCP](https://img.shields.io/badge/Model_Context_Protocol-server-000000)
![Jira](https://img.shields.io/badge/Jira_Cloud-REST_API-0052CC?logo=jira&logoColor=white)

Servidor **MCP (Model Context Protocol)** em Python que permite a um agente de IA — como o **Codex** — consultar e operar o **Jira Cloud**: buscar issues por JQL, criar e atualizar tarefas, comentar, mover no fluxo e trocar anexos, com controles de segurança para uso local.

## Como funciona

```text
Codex (cliente MCP) ──stdio──► jira_mcp_server ──HTTPS + Basic Auth (API token)──► Jira Cloud REST API
                                   │
                                   ├─ tools específicas (issues, board, transições, anexos)
                                   └─ jira_request: qualquer endpoint /rest/api/... ou /rest/agile/...
```

## Tools disponíveis

| Tool | O que faz |
| --- | --- |
| `jira_whoami` | Valida as credenciais (`/rest/api/3/myself`) |
| `jira_search_issues` | Busca issues via JQL (`/rest/api/3/search/jql`) |
| `jira_get_issue` / `jira_create_issue` / `jira_update_issue` | Consulta, cria e atualiza issues |
| `jira_add_comment` | Adiciona comentário (formato ADF) |
| `jira_get_transitions` / `jira_transition_issue` | Lista e executa transições do workflow |
| `jira_get_board` / `jira_get_board_configuration` / `jira_get_board_issues` | Dados do board (Jira Software) |
| `jira_upload_attachment` / `jira_download_attachment` | Envia e baixa anexos dentro de `JIRA_ATTACHMENT_ROOT` |
| `jira_request` | Chamada genérica a qualquer endpoint REST do Jira |

Também expõe os *resources* `jira://site` (configuração sanitizada) e `jira://examples`, e o *prompt* `jira_api_helper`.

## Segurança

- **Modo somente leitura:** `JIRA_READ_ONLY=true` bloqueia qualquer método diferente de `GET`.
- **Rotas restritas:** apenas caminhos relativos sob `/rest/api/` e `/rest/agile/`; URLs completas e `..` são rejeitados.
- **Cabeçalhos protegidos:** `Authorization` e `Host` não podem ser sobrescritos pelo agente.
- **Anexos confinados:** upload e download só dentro da pasta `JIRA_ATTACHMENT_ROOT`.
- Credenciais apenas por variáveis de ambiente ou `.env` (ignorado pelo Git).

## Instalação

Requer Python 3.10+.

```bash
git clone https://github.com/LuizPazdziora/MCP-Jira-teste-Codex.git
cd MCP-Jira-teste-Codex
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -e .
cp .env.example .env               # Windows: Copy-Item .env.example .env
```

Preencha o `.env`:

```env
JIRA_BASE_URL=https://sua-empresa.atlassian.net
JIRA_EMAIL=seu-email@exemplo.com
JIRA_API_TOKEN=seu-token
JIRA_PROJECT_KEY=MCP
JIRA_BOARD_ID=2
```

**Como gerar o token:** acesse <https://id.atlassian.com/manage-profile/security/api-tokens>, crie um token com expiração curta e copie-o na hora (ele não aparece de novo). Nunca versione o `.env`.

Teste o servidor:

```bash
python -m jira_mcp_server.server
```

Se ele ficar aguardando entrada, está correto: o transporte `stdio` espera um cliente MCP.

## Configuração no Codex

Pela CLI, apontando para o Python da `.venv`:

```bash
codex mcp add jira -- <caminho-do-projeto>/.venv/bin/python -m jira_mcp_server.server
codex mcp list
```

Ou manualmente no `config.toml` do Codex — veja o modelo em [`configs/codex-mcp.example.toml`](configs/codex-mcp.example.toml).

## Exemplos com `jira_request`

```json
{ "method": "GET", "path": "/rest/api/3/search/jql",
  "query": { "jql": "project=MCP ORDER BY updated DESC", "maxResults": 25 } }
```

```json
{ "method": "POST", "path": "/rest/api/3/issue",
  "body": { "fields": { "project": { "key": "MCP" }, "summary": "Criada pelo MCP", "issuetype": { "name": "Task" } } } }
```

## Testes

```bash
pip install -e ".[dev]"
python -m pytest -q
```

Os testes usam um transporte HTTP simulado (sem acessar o Jira) e cobrem as regras de segurança, a montagem das requisições e a validação de configuração.

## Autor

**Luiz Fernando Pazdziora Costa** — Sistemas de Informação e Negócios (ESPM) · [GitHub](https://github.com/LuizPazdziora)
