import httpx
import pytest

from jira_mcp_server import server


@pytest.fixture(autouse=True)
def jira_env(monkeypatch, tmp_path):
    monkeypatch.setenv("JIRA_BASE_URL", "https://exemplo.atlassian.net")
    monkeypatch.setenv("JIRA_EMAIL", "dev@exemplo.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "token-de-teste")
    monkeypatch.setenv("JIRA_READ_ONLY", "false")
    monkeypatch.setenv("JIRA_ATTACHMENT_ROOT", str(tmp_path))


@pytest.fixture
def capture(monkeypatch):
    """Substitui o transporte HTTP por um mock e guarda as requisicoes enviadas."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"ok": True})

    real_client = httpx.Client

    def fake_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(server.httpx, "Client", fake_client)
    return calls


@pytest.mark.parametrize("path", ["/rest/api/3/myself", "rest/agile/1.0/board/2"])
def test_normalize_path_aceita_rotas_jira(path):
    assert server._normalize_path(path).startswith("/rest/")


@pytest.mark.parametrize(
    "path",
    ["https://evil.example/rest/api/3", "/rest/api/../../admin", "/wiki/api/v2/pages", ""],
)
def test_normalize_path_bloqueia_rotas_invalidas(path):
    with pytest.raises(ValueError):
        server._normalize_path(path)


def test_read_only_bloqueia_escrita(monkeypatch):
    monkeypatch.setenv("JIRA_READ_ONLY", "true")
    with pytest.raises(PermissionError):
        server.JiraClient().request("POST", "/rest/api/3/issue", body={})


def test_request_monta_url_e_autenticacao(capture):
    server.JiraClient().request("GET", "/rest/api/3/myself", query={"expand": "groups"})
    [req] = capture
    assert str(req.url) == "https://exemplo.atlassian.net/rest/api/3/myself?expand=groups"
    assert req.headers["Authorization"].startswith("Basic ")


def test_cabecalho_authorization_nao_pode_ser_sobrescrito(capture):
    server.JiraClient().request("GET", "/rest/api/3/myself", extra_headers={"Authorization": "Bearer x"})
    assert capture[0].headers["Authorization"].startswith("Basic ")


def test_anexo_fora_da_pasta_permitida(tmp_path):
    with pytest.raises(ValueError):
        server._assert_inside_root(tmp_path.parent / "segredo.txt", tmp_path)


def test_configuracao_obrigatoria(monkeypatch):
    monkeypatch.delenv("JIRA_API_TOKEN")
    with pytest.raises(server.JiraConfigError):
        server.JiraClient()
