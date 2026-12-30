import asyncio
import os

os.environ.setdefault("PUBLIC_HOST", "test-mcp.example")
os.environ.setdefault("KENAR_API_KEY", "unit-test-key")
os.environ.setdefault("MCP_ACCESS_TOKEN", "unit-test-token")

import server


def call_asgi(app, scope):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(app(scope, receive, send))
    return sent


class RecordingApp:
    def __init__(self):
        self.called = False

    async def __call__(self, scope, receive, send):
        self.called = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


def test_bearer_gate_allows_known_origin_preflight(monkeypatch):
    inner = RecordingApp()
    gate = server.BearerGate(inner, ["https://chatgpt.com"])
    events = call_asgi(gate, {
        "type": "http",
        "method": "OPTIONS",
        "path": "/mcp",
        "headers": [(b"origin", b"https://chatgpt.com")],
    })
    assert events[0]["status"] == 204
    headers = dict(events[0]["headers"])
    assert headers[b"access-control-allow-origin"] == b"https://chatgpt.com"
    assert b"mcp-session-id" in headers[b"access-control-allow-headers"]
    assert inner.called is False


def test_bearer_gate_rejects_unlisted_origin():
    gate = server.BearerGate(RecordingApp(), ["https://chatgpt.com"])
    events = call_asgi(gate, {
        "type": "http",
        "method": "OPTIONS",
        "path": "/mcp",
        "headers": [(b"origin", b"https://attacker.example")],
    })
    assert events[0]["status"] == 403


def test_bearer_gate_rejects_missing_or_invalid_token(monkeypatch):
    monkeypatch.setenv("MCP_ACCESS_TOKEN", "expected-secret")
    gate = server.BearerGate(RecordingApp(), ["https://chatgpt.com"])
    events = call_asgi(gate, {
        "type": "http",
        "method": "POST",
        "path": "/mcp",
        "headers": [],
    })
    assert events[0]["status"] == 401


def test_bearer_gate_accepts_valid_token(monkeypatch):
    monkeypatch.setenv("MCP_ACCESS_TOKEN", "expected-secret")
    inner = RecordingApp()
    gate = server.BearerGate(inner, ["https://chatgpt.com"])
    events = call_asgi(gate, {
        "type": "http",
        "method": "POST",
        "path": "/mcp",
        "headers": [(b"authorization", b"Bearer expected-secret")],
    })
    assert inner.called is True
    assert events[0]["status"] == 200



def test_bearer_gate_adds_cors_headers_to_actual_mcp_response(monkeypatch):
    monkeypatch.setenv("MCP_ACCESS_TOKEN", "expected-secret")
    gate = server.BearerGate(RecordingApp(), ["https://chatgpt.com"])
    events = call_asgi(gate, {
        "type": "http",
        "method": "POST",
        "path": "/mcp",
        "headers": [
            (b"origin", b"https://chatgpt.com"),
            (b"authorization", b"Bearer expected-secret"),
        ],
    })
    headers = dict(events[0]["headers"])
    assert events[0]["status"] == 200
    assert headers[b"access-control-allow-origin"] == b"https://chatgpt.com"
    assert headers[b"vary"] == b"Origin"


def test_bearer_gate_rejects_unlisted_origin_on_actual_request(monkeypatch):
    monkeypatch.setenv("MCP_ACCESS_TOKEN", "expected-secret")
    gate = server.BearerGate(RecordingApp(), ["https://chatgpt.com"])
    events = call_asgi(gate, {
        "type": "http",
        "method": "POST",
        "path": "/mcp",
        "headers": [
            (b"origin", b"https://attacker.example"),
            (b"authorization", b"Bearer expected-secret"),
        ],
    })
    assert events[0]["status"] == 403
