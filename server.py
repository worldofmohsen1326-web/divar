"""Remote MCP server exposing Divar Kenar public Finder operations."""
from __future__ import annotations

import json
import os
import secrets
from typing import Any, Optional

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from kenar_client import KenarAPIError, KenarFinderClient

mcp = MCPServer("divar-kenar-public-finder")


@mcp.tool()
def kenar_configuration_status() -> dict[str, Any]:
    """Report whether secrets are configured; does not validate API permissions."""
    return {
        "kenar_api_key_configured": bool(os.getenv("KENAR_API_KEY")),
        "mcp_access_token_configured": bool(os.getenv("MCP_ACCESS_TOKEN")),
        "note": "Configuration presence is not proof of API authorization.",
    }


@mcp.tool()
def divar_get_taxonomy(resource: str, city_slug: Optional[str] = None) -> dict[str, Any]:
    """Get current Kenar identifiers for categories, cities, or districts.

    Use resource='categories' or 'cities' for complete lists. Use
    resource='districts' with city_slug='tehran' to fetch Tehran district slugs.
    These values are required by the Finder search tool and should not be guessed.
    """
    try:
        return KenarFinderClient().get_taxonomy(resource, city_slug=city_slug)
    except KenarAPIError as exc:
        raise RuntimeError(str(exc)) from None


@mcp.tool()
def divar_search_public_posts(
    category: str,
    city: str,
    query_text: Optional[str] = None,
    districts: Optional[list[str]] = None,
    query_filters: Optional[str] = None,
) -> dict[str, Any]:
    """Search public listings. category/city must be Kenar taxonomy identifiers."""
    filters: Optional[dict[str, Any]] = None
    if query_filters:
        try:
            parsed = json.loads(query_filters)
        except json.JSONDecodeError:
            raise ValueError("query_filters must be valid JSON") from None
        if not isinstance(parsed, dict):
            raise ValueError("query_filters must encode a JSON object")
        filters = parsed
    try:
        return KenarFinderClient().search(
            category=category, city=city, districts=districts,
            query=filters, query_text=query_text,
        )
    except KenarAPIError as exc:
        raise RuntimeError(str(exc)) from None


@mcp.tool()
def divar_get_public_post(token: str) -> dict[str, Any]:
    """Fetch public details for a listing token; requires GET_POST permission."""
    try:
        return KenarFinderClient().get_post(token)
    except KenarAPIError as exc:
        raise RuntimeError(str(exc)) from None


class BearerGate:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()
        if path == "/health" and method == "GET":
            missing = [key for key in ("KENAR_API_KEY", "MCP_ACCESS_TOKEN")
                       if not os.getenv(key, "").strip()]
            status = 503 if missing else 200
            payload = {"status": "not_ready", "missing": missing} if missing else {"status": "ok"}
            body = json.dumps(payload).encode("utf-8")
            await send({"type": "http.response.start", "status": status,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"cache-control", b"no-store")]})
            await send({"type": "http.response.body", "body": body})
            return
        expected = os.getenv("MCP_ACCESS_TOKEN", "")
        if not expected:
            await self._reject(send, 503, "MCP_ACCESS_TOKEN is not configured")
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth = headers.get(b"authorization", b"").decode("latin-1")
        supplied = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not supplied or not secrets.compare_digest(supplied, expected):
            await self._reject(send, 401, "Unauthorized")
            return
        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send: Any, status: int, message: str) -> None:
        body = json.dumps({"error": message}).encode("utf-8")
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"),
                                (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": body})


def _build_app() -> Any:
    public_host = os.getenv("PUBLIC_HOST", "").strip() or os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if not public_host:
        raise RuntimeError("Set PUBLIC_HOST or deploy on Render with RENDER_EXTERNAL_HOSTNAME available")
    allowed_origins = [x.strip() for x in os.getenv(
        "ALLOWED_ORIGINS", "https://chatgpt.com,https://chat.openai.com"
    ).split(",") if x.strip()]
    security = TransportSecuritySettings(
        allowed_hosts=[public_host, f"{public_host}:*"],
        allowed_origins=allowed_origins,
    )
    return BearerGate(mcp.streamable_http_app(transport_security=security))


app = _build_app()
