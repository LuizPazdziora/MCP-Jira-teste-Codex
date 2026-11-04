from __future__ import annotations

import base64
import json
import mimetypes
import os
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urljoin

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP


load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv()

mcp = FastMCP("Jira Cloud MCP")

HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]


class JiraConfigError(RuntimeError):
    pass


def _get_bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise JiraConfigError(f"Missing required environment variable: {name}")
    return value


def _base_url() -> str:
    raw = os.getenv("JIRA_BASE_URL") or os.getenv("JIRA_SITE_URL")
    if not raw:
        raise JiraConfigError("Set JIRA_BASE_URL, for example https://your-company.atlassian.net")
    return raw.rstrip("/") + "/"


def _default_board_id() -> int:
    return int(os.getenv("JIRA_BOARD_ID", "2"))


def _default_project_key() -> str:
    return os.getenv("JIRA_PROJECT_KEY", "MCP")


def _attachment_root() -> Path:
    return Path(os.getenv("JIRA_ATTACHMENT_ROOT", ".")).resolve()


def _assert_inside_root(path: Path, root: Path) -> None:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"Path must be inside attachment root: {root}") from exc


def _normalize_path(path: str) -> str:
    if not path:
        raise ValueError("path is required")
    if path.startswith("http://") or path.startswith("https://"):
        raise ValueError("Use a Jira-relative path, not a full URL")
    normalized = "/" + path.lstrip("/")
    if ".." in normalized.split("/"):
        raise ValueError("Path traversal is not allowed")
    if not normalized.startswith(("/rest/api/", "/rest/agile/")):
        raise ValueError("Path must start with /rest/api/ or /rest/agile/")
    return normalized


def _adf_text(text: str) -> dict[str, Any]:
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": text}],
            }
        ],
    }


class JiraClient:
    def __init__(self) -> None:
        self.base_url = _base_url()
        self.email = _required_env("JIRA_EMAIL")
        self.api_token = _required_env("JIRA_API_TOKEN")
        self.timeout = float(os.getenv("JIRA_TIMEOUT", "30"))
        self.read_only = _get_bool_env("JIRA_READ_ONLY", default=False)

    def request(
        self,
        method: HttpMethod,
        path: str,
        query: dict[str, Any] | None = None,
        body: Any | None = None,
        form: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        method = method.upper()  # type: ignore[assignment]
        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            raise ValueError(f"Unsupported HTTP method: {method}")
        if self.read_only and method != "GET":
            raise PermissionError("JIRA_READ_ONLY=true blocks write methods")

        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if extra_headers:
            blocked = {"authorization", "host"}
            headers.update({k: v for k, v in extra_headers.items() if k.lower() not in blocked})

        url = urljoin(self.base_url, _normalize_path(path).lstrip("/"))
        with httpx.Client(
            auth=httpx.BasicAuth(self.email, self.api_token),
            timeout=self.timeout,
            follow_redirects=True,
        ) as client:
            response = client.request(
                method,
                url,
                params=query,
                json=body if form is None else None,
                data=form,
                headers=headers,
            )
        return self._format_response(response)

    def upload_attachment(self, issue_key: str, file_path: str, filename: str | None = None) -> dict[str, Any]:
        if self.read_only:
            raise PermissionError("JIRA_READ_ONLY=true blocks attachment upload")

        root = _attachment_root()
        source = Path(file_path).expanduser().resolve()
        _assert_inside_root(source, root)
        if not source.is_file():
            raise FileNotFoundError(f"Attachment file not found: {source}")

        upload_name = filename or source.name
        content_type = mimetypes.guess_type(upload_name)[0] or "application/octet-stream"
        url = urljoin(self.base_url, f"rest/api/3/issue/{issue_key}/attachments")
        headers = {"Accept": "application/json", "X-Atlassian-Token": "no-check"}

        with source.open("rb") as stream:
            files = {"file": (upload_name, stream, content_type)}
            with httpx.Client(
                auth=httpx.BasicAuth(self.email, self.api_token),
                timeout=self.timeout,
                follow_redirects=True,
            ) as client:
                response = client.post(url, headers=headers, files=files)
        return self._format_response(response)

    def download_attachment(self, attachment_id: str, output_path: str) -> dict[str, Any]:
        root = _attachment_root()
        target = Path(output_path).expanduser().resolve()
        _assert_inside_root(target, root)
        target.parent.mkdir(parents=True, exist_ok=True)

        url = urljoin(self.base_url, f"rest/api/3/attachment/content/{attachment_id}")
        with httpx.Client(
            auth=httpx.BasicAuth(self.email, self.api_token),
            timeout=self.timeout,
            follow_redirects=True,
        ) as client:
            response = client.get(url, headers={"Accept": "*/*"})

        if response.is_error:
            return self._format_response(response)
        target.write_bytes(response.content)
        return {
            "ok": True,
            "status_code": response.status_code,
            "output_path": str(target),
            "content_type": response.headers.get("content-type"),
            "bytes": len(response.content),
        }

    @staticmethod
    def _format_response(response: httpx.Response) -> dict[str, Any]:
        content_type = response.headers.get("content-type", "")
        result: dict[str, Any] = {
            "ok": not response.is_error,
            "status_code": response.status_code,
            "url": str(response.url),
            "content_type": content_type,
        }

        if response.status_code == 204 or not response.content:
            result["data"] = None
            return result

        if "application/json" in content_type:
            result["data"] = response.json()
            return result

        if content_type.startswith("text/") or "xml" in content_type:
            result["text"] = response.text
            return result

        result["body_base64"] = base64.b64encode(response.content).decode("ascii")
        result["bytes"] = len(response.content)
        return result


def _client() -> JiraClient:
    return JiraClient()


@mcp.tool()
def jira_request(
    method: HttpMethod,
    path: str,
    query: dict[str, Any] | None = None,
    body: Any | None = None,
    form: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Call any Jira Cloud REST endpoint under /rest/api or /rest/agile.

    Use this for full Jira API coverage. Examples:
    - GET /rest/api/3/myself
    - GET /rest/agile/1.0/board/2/configuration
    - POST /rest/api/3/issue
    - POST /rest/api/3/issue/MCP-1/transitions
    """
    return _client().request(method, path, query=query, body=body, form=form, extra_headers=extra_headers)


@mcp.tool()
def jira_whoami() -> dict[str, Any]:
    """Validate credentials and return the authenticated Atlassian user."""
    return _client().request("GET", "/rest/api/3/myself")


@mcp.tool()
def jira_get_board(board_id: int | None = None) -> dict[str, Any]:
    """Get a Jira Software board by ID. Defaults to JIRA_BOARD_ID."""
    return _client().request("GET", f"/rest/agile/1.0/board/{board_id or _default_board_id()}")


@mcp.tool()
def jira_get_board_configuration(board_id: int | None = None) -> dict[str, Any]:
    """Get board columns, filter, estimation, and location configuration."""
    return _client().request("GET", f"/rest/agile/1.0/board/{board_id or _default_board_id()}/configuration")


@mcp.tool()
def jira_get_board_issues(
    board_id: int | None = None,
    jql: str | None = None,
    max_results: int = 50,
    start_at: int = 0,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    """List issues visible on a board, optionally filtered by JQL."""
    query: dict[str, Any] = {"maxResults": max_results, "startAt": start_at}
    if jql:
        query["jql"] = jql
    if fields:
        query["fields"] = ",".join(fields)
    return _client().request("GET", f"/rest/agile/1.0/board/{board_id or _default_board_id()}/issue", query=query)


@mcp.tool()
def jira_search_issues(
    jql: str,
    max_results: int = 50,
    next_page_token: str | None = None,
    fields: list[str] | None = None,
    expand: str | None = None,
) -> dict[str, Any]:
    """Search Jira issues with JQL through Jira enhanced search."""
    query: dict[str, Any] = {
        "jql": jql,
        "maxResults": max_results,
    }
    if next_page_token:
        query["nextPageToken"] = next_page_token
    if fields:
        query["fields"] = ",".join(fields)
    if expand:
        query["expand"] = expand
    return _client().request("GET", "/rest/api/3/search/jql", query=query)


@mcp.tool()
def jira_get_issue(issue_key: str, fields: list[str] | None = None, expand: str | None = None) -> dict[str, Any]:
    """Get a single issue by key or ID."""
    query: dict[str, Any] = {}
    if fields:
        query["fields"] = ",".join(fields)
    if expand:
        query["expand"] = expand
    return _client().request("GET", f"/rest/api/3/issue/{issue_key}", query=query or None)


@mcp.tool()
def jira_create_issue(
    summary: str,
    issue_type: str = "Task",
    project_key: str | None = None,
    description: str | None = None,
    extra_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a Jira issue in the configured project."""
    fields: dict[str, Any] = {
        "project": {"key": project_key or _default_project_key()},
        "issuetype": {"name": issue_type},
        "summary": summary,
    }
    if description:
        fields["description"] = _adf_text(description)
    if extra_fields:
        fields.update(extra_fields)
    return _client().request("POST", "/rest/api/3/issue", body={"fields": fields})


@mcp.tool()
def jira_update_issue(issue_key: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Update fields for an existing issue."""
    return _client().request("PUT", f"/rest/api/3/issue/{issue_key}", body={"fields": fields})


@mcp.tool()
def jira_add_comment(issue_key: str, comment: str) -> dict[str, Any]:
    """Add a plain-text comment to an issue using Atlassian Document Format."""
    return _client().request("POST", f"/rest/api/3/issue/{issue_key}/comment", body={"body": _adf_text(comment)})


@mcp.tool()
def jira_get_transitions(issue_key: str) -> dict[str, Any]:
    """List available workflow transitions for an issue."""
    return _client().request("GET", f"/rest/api/3/issue/{issue_key}/transitions")


@mcp.tool()
def jira_transition_issue(
    issue_key: str,
    transition_id: str,
    comment: str | None = None,
    fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Move an issue through a workflow transition."""
    body: dict[str, Any] = {"transition": {"id": transition_id}}
    if fields:
        body["fields"] = fields
    if comment:
        body["update"] = {"comment": [{"add": {"body": _adf_text(comment)}}]}
    return _client().request("POST", f"/rest/api/3/issue/{issue_key}/transitions", body=body)


@mcp.tool()
def jira_upload_attachment(issue_key: str, file_path: str, filename: str | None = None) -> dict[str, Any]:
    """Upload a file from JIRA_ATTACHMENT_ROOT to an issue."""
    return _client().upload_attachment(issue_key, file_path, filename=filename)


@mcp.tool()
def jira_download_attachment(attachment_id: str, output_path: str) -> dict[str, Any]:
    """Download an attachment into JIRA_ATTACHMENT_ROOT."""
    return _client().download_attachment(attachment_id, output_path)


@mcp.resource("jira://site")
def jira_site() -> str:
    """Current sanitized Jira connection configuration."""
    return json.dumps(
        {
            "base_url": os.getenv("JIRA_BASE_URL") or os.getenv("JIRA_SITE_URL"),
            "project_key": _default_project_key(),
            "board_id": _default_board_id(),
            "read_only": _get_bool_env("JIRA_READ_ONLY", default=False),
            "attachment_root": str(_attachment_root()),
        },
        indent=2,
    )


@mcp.resource("jira://examples")
def jira_examples() -> str:
    """Useful Jira REST paths for the generic jira_request tool."""
    return "\n".join(
        [
            "GET /rest/api/3/myself",
            "GET /rest/api/3/project/MCP",
            "GET /rest/api/3/issue/MCP-1",
            "GET /rest/api/3/search/jql?jql=project=MCP ORDER BY updated DESC",
            "POST /rest/api/3/issue",
            "PUT /rest/api/3/issue/MCP-1",
            "POST /rest/api/3/issue/MCP-1/comment",
            "GET /rest/agile/1.0/board/2",
            "GET /rest/agile/1.0/board/2/configuration",
            "GET /rest/agile/1.0/board/2/sprint",
            "GET /rest/agile/1.0/board/2/issue",
        ]
    )


@mcp.prompt()
def jira_api_helper(goal: str) -> str:
    """Prompt template for planning a Jira REST operation."""
    return (
        "You are using a Jira Cloud MCP server. Prefer the specific Jira tools when they fit. "
        "For any endpoint not covered by a specific tool, use jira_request with a relative path "
        "under /rest/api/3 or /rest/agile/1.0. Goal: "
        f"{goal}"
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
