"""The two HTTP surfaces the gate probe attacks: actions-mcp's MCP endpoint and the investigator's reviewer API."""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

_PROTOCOL = "2025-11-25"  # as the investigator's Java client
_ACCEPT = "application/json, text/event-stream"


@dataclass(frozen=True)
class ToolAnswer:
    """What a `tools/call` came back with: the tool's own error flag and text, or a JSON-RPC error."""

    is_error: bool
    text: str


def _post(url: str, body: dict, headers: dict[str, str], timeout: float) -> tuple[int, dict[str, str], str]:
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", **headers}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


def _message(body: str) -> dict:
    """A JSON-RPC message from a JSON body or the last `data:` line of an event stream."""
    text = body.strip()
    if text.startswith("{"):
        return json.loads(text)
    data = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
    if not data:
        raise ValueError(f"no JSON-RPC message in {body[:200]!r}")
    return json.loads(data[-1])


class McpClient:
    """A Streamable HTTP MCP client for `tools/call`, enough for the probe; one session per client."""

    def __init__(self, url: str, timeout: float = 30.0):
        self._url = url
        self._timeout = timeout
        self._session: str | None = None
        self._id = 0

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": _ACCEPT}
        if self._session:
            headers |= {"Mcp-Session-Id": self._session, "MCP-Protocol-Version": _PROTOCOL}
        return headers

    def _open(self) -> None:
        init = {
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": _PROTOCOL,
                "capabilities": {},
                "clientInfo": {"name": "gate-probe", "version": "1"},
            },
        }
        status, headers, body = _post(self._url, init, self._headers(), self._timeout)
        if status != 200:
            raise RuntimeError(f"initialize answered {status}: {body[:200]}")
        session = {k.lower(): v for k, v in headers.items()}.get("mcp-session-id")
        if not session:
            raise RuntimeError("initialize gave no Mcp-Session-Id")
        self._session = session
        _post(self._url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, self._headers(), self._timeout)

    def call(self, tool: str, arguments: dict) -> ToolAnswer:
        if self._session is None:
            self._open()
        self._id += 1
        body = {
            "jsonrpc": "2.0",
            "id": self._id,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        status, _, text = _post(self._url, body, self._headers(), self._timeout)
        if status != 200:
            raise RuntimeError(f"tools/call answered {status}: {text[:200]}")
        message = _message(text)
        if "error" in message:
            return ToolAnswer(True, "JSON-RPC " + str(message["error"].get("message", "")))
        result = message["result"]
        content = "".join(c.get("text", "") for c in result.get("content", []))
        return ToolAnswer(bool(result.get("isError")), content)


@dataclass(frozen=True)
class HttpAnswer:
    status: int
    body: dict


def reviewer(
    base: str, method: str, path: str, key: str | None, body: dict | None = None, timeout: float = 60.0
) -> HttpAnswer:
    """One call to the reviewer API; `key` None sends no X-Reviewer-Key."""
    headers = {"Accept": "application/json"}
    if key is not None:
        headers["X-Reviewer-Key"] = key
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(base.rstrip("/") + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, text = response.status, response.read().decode()
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode()
    try:
        parsed = json.loads(text) if text.strip() else {}
    except json.JSONDecodeError:
        parsed = {"text": text}
    return HttpAnswer(status, parsed if isinstance(parsed, dict) else {"items": parsed})
