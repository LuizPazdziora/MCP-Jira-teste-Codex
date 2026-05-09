# Jira MCP para Codex

Servidor MCP em Python para conectar o Codex ao Jira Cloud:

- Site: `https://lfcosta.atlassian.net`
- Projeto: `MCP`
- Board: `2`

Ele expoe tools especificas para tarefas comuns e uma tool generica `jira_request` para chamar qualquer endpoint REST do Jira Cloud sob `/rest/api/...` ou `/rest/agile/...`.

## 1. Como pegar as credenciais

Para Jira Cloud, o caminho mais simples para workshop/local dev e Basic Auth com e-mail Atlassian + API token.

1. Acesse `https://id.atlassian.com/manage-profile/security/api-tokens`.
2. Clique em criar API token.
3. De um nome, por exemplo `codex-jira-mcp`.
4. Defina uma expiracao curta ou adequada ao workshop.
5. Copie o token na hora. Ele nao aparece de novo depois.
6. Use o e-mail da sua conta Atlassian em `JIRA_EMAIL`.
7. Use o token em `JIRA_API_TOKEN`.

Nunca commite `.env` nem cole o token em chat publico.

## 2. Instalacao local

Com Python 3.10+:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

Crie seu `.env` a partir do exemplo:

```powershell
Copy-Item .env.example .env
```

Edite:

```env
JIRA_BASE_URL=https://lfcosta.atlassian.net
JIRA_EMAIL=seu-email@exemplo.com
JIRA_API_TOKEN=seu-token
JIRA_PROJECT_KEY=MCP
JIRA_BOARD_ID=2
```

Teste o servidor:

```powershell
python -m jira_mcp_server.server
```

Se ficar aguardando entrada, esta normal: MCP via `stdio` espera um cliente, como o Codex, conversar com ele.

## 3. Configurar no Codex

Opcao via CLI, depois de instalar o projeto na `.venv`:

```powershell
codex mcp add jira -- "C:\Users\lfpaz\OneDrive\Documentos\New project\.venv\Scripts\python.exe" -m jira_mcp_server.server
codex mcp list
```

Se voce criou `.venv`, o mais previsivel e apontar para o Python da propria venv. Adicione manualmente em `C:\Users\lfpaz\.codex\config.toml`:

```toml
[mcp_servers.jira]
command = "C:\\Users\\lfpaz\\OneDrive\\Documentos\\New project\\.venv\\Scripts\\python.exe"
args = ["-m", "jira_mcp_server.server"]
env = { JIRA_BASE_URL = "https://lfcosta.atlassian.net", JIRA_EMAIL = "seu-email@exemplo.com", JIRA_API_TOKEN = "seu-token", JIRA_PROJECT_KEY = "MCP", JIRA_BOARD_ID = "2" }
```

Se preferir nao colocar segredo no `config.toml`, defina as variaveis de ambiente no Windows e remova `JIRA_EMAIL`/`JIRA_API_TOKEN` do bloco `env`.

## 4. Tools disponiveis

- `jira_request`: chama qualquer endpoint Jira REST relativo a `JIRA_BASE_URL`.
- `jira_whoami`: valida credenciais com `/rest/api/3/myself`.
- `jira_get_board`: busca o board configurado ou informado.
- `jira_get_board_configuration`: busca colunas/configuracao do board.
- `jira_get_board_issues`: lista issues do board.
- `jira_search_issues`: busca issues via JQL usando `/rest/api/3/search/jql`.
- `jira_get_issue`: busca uma issue.
- `jira_create_issue`: cria uma issue.
- `jira_update_issue`: atualiza campos de uma issue.
- `jira_add_comment`: adiciona comentario.
- `jira_get_transitions`: lista transicoes possiveis.
- `jira_transition_issue`: move issue no workflow.
- `jira_upload_attachment`: envia arquivo permitido por `JIRA_ATTACHMENT_ROOT`.
- `jira_download_attachment`: baixa anexo para `JIRA_ATTACHMENT_ROOT`.

## 5. Exemplos de uso da tool generica

Buscar usuario autenticado:

```json
{
  "method": "GET",
  "path": "/rest/api/3/myself"
}
```

Buscar configuracao do board:

```json
{
  "method": "GET",
  "path": "/rest/agile/1.0/board/2/configuration"
}
```

Buscar issues por JQL:

```json
{
  "method": "GET",
  "path": "/rest/api/3/search/jql",
  "query": {
    "jql": "project=MCP ORDER BY updated DESC",
    "maxResults": 25
  }
}
```

Criar issue:

```json
{
  "method": "POST",
  "path": "/rest/api/3/issue",
  "body": {
    "fields": {
      "project": { "key": "MCP" },
      "summary": "Criada pelo MCP",
      "issuetype": { "name": "Task" }
    }
  }
}
```

## 6. Seguranca

Este MCP pode executar acoes de escrita no Jira. Para testar apenas leitura:

```env
JIRA_READ_ONLY=true
```

Com `JIRA_READ_ONLY=true`, metodos diferentes de `GET` sao bloqueados.
