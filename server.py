"""Remote MCP server for Divar Kenar public housing search."""
from __future__ import annotations

import json
import os
import secrets
from typing import Any, Optional

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from kenar_client import KenarAPIError, KenarFinderClient, summarize_post

mcp = MCPServer("divar-kenar-public-finder")

MAX_AREA_TERMS = 5
MAX_DETAIL_BATCH = 10


def _client() -> KenarFinderClient:
    return KenarFinderClient()


def _parse_filters(query_filters: Optional[str]) -> Optional[dict[str, Any]]:
    if not query_filters:
        return None
    try:
        parsed = json.loads(query_filters)
    except json.JSONDecodeError:
        raise ValueError("query_filters must be valid JSON") from None
    if not isinstance(parsed, dict):
        raise ValueError("query_filters must encode a JSON object")
    # Full validation is performed by KenarFinderClient.search.
    return parsed


def _safe_error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, KenarAPIError):
        return {
            "error": str(exc),
            "http_status": exc.status_code,
            "retry_after": exc.retry_after,
        }
    return {"error": str(exc)}


@mcp.tool()
def kenar_configuration_status() -> dict[str, Any]:
    """Report secret presence only; this does not verify API permissions."""
    return {
        "kenar_api_key_configured": bool(os.getenv("KENAR_API_KEY", "").strip()),
        "mcp_access_token_configured": bool(os.getenv("MCP_ACCESS_TOKEN", "").strip()),
        "public_host_configured": bool(
            os.getenv("PUBLIC_HOST", "").strip()
            or os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
        ),
        "note": "Configuration presence is not proof of API authorization or live connectivity.",
    }


@mcp.tool()
def divar_check_api_connection() -> dict[str, Any]:
    """Perform one safe, read-only Kenar Assets request to verify the API key."""
    try:
        return _client().check_connection()
    except KenarAPIError as exc:
        return {"authorized": False, **_safe_error(exc)}
    except ValueError as exc:
        return {"authorized": False, **_safe_error(exc)}


@mcp.tool()
def divar_get_taxonomy(
    resource: str,
    city_slug: Optional[str] = None,
    category_slug: Optional[str] = None,
) -> dict[str, Any]:
    """Get live categories, cities, districts, permissions, OAuth scopes, or a submit schema.

    Use the returned slugs verbatim in subsequent search calls. Do not guess taxonomy values.
    For districts, pass city_slug. For submit_schema, pass category_slug.
    """
    try:
        return _client().get_asset(
            resource, city_slug=city_slug, category_slug=category_slug
        )
    except (KenarAPIError, ValueError) as exc:
        raise RuntimeError(str(exc)) from None


@mcp.tool()
def divar_search_public_posts(
    category: str,
    city: str,
    query_text: Optional[str] = None,
    districts: Optional[list[str]] = None,
    query_filters: Optional[str] = None,
) -> dict[str, Any]:
    """Search up to 100 published public listings using verified Kenar category/city/district slugs.

    query_filters is JSON. Supported fields: size, production_year, rent, credit, usage
    (each supports min/max), rooms (list), brand_model (list), only_with_parking (boolean).
    Finder V2 does not provide pagination; last_modified_at is not original publish time.
    """
    filters = _parse_filters(query_filters)
    try:
        result = _client().search(
            category=category,
            city=city,
            districts=districts,
            query=filters,
            query_text=query_text,
        )
    except (KenarAPIError, ValueError) as exc:
        raise RuntimeError(str(exc)) from None
    posts = result.get("posts") or []
    return {
        "search": {
            "category": category,
            "city": city,
            "districts": districts or [],
            "query_text": query_text,
            "query_filters": filters or {},
        },
        "result_count": len(posts),
        "finder_per_request_cap": 100,
        "pagination_available": False,
        "posts": [summarize_post(post) for post in posts if isinstance(post, dict)],
        "raw_posts": posts,
    }


@mcp.tool()
def divar_search_property_area(
    category: str,
    city: str,
    search_terms: list[str],
    districts: Optional[list[str]] = None,
    query_filters: Optional[str] = None,
    detail_limit: int = 0,
) -> dict[str, Any]:
    """Search several neighborhood/street phrases for one housing category and deduplicate by token.

    Use this for focused street coverage (for example خیابان خشی، مهرجو، مستوفی،
    مهرآور، شواخ). Each distinct term consumes one Finder request. Maximum 5
    terms per call. Optionally fetch public details for up to 10 first unique results.
    Category/city/district values must come from divar_get_taxonomy.
    """
    if not isinstance(search_terms, list) or not search_terms:
        raise ValueError("search_terms must be a non-empty list")
    if len(search_terms) > MAX_AREA_TERMS:
        raise ValueError(f"search_terms may contain at most {MAX_AREA_TERMS} terms")
    normalized_terms = []
    for term in search_terms:
        if not isinstance(term, str) or not term.strip():
            raise ValueError("every search term must be a non-empty string")
        term = term.strip()
        if len(term) > 128:
            raise ValueError("each search term must be at most 128 characters")
        if term not in normalized_terms:
            normalized_terms.append(term)
    if isinstance(detail_limit, bool) or not isinstance(detail_limit, int):
        raise ValueError("detail_limit must be an integer")
    if detail_limit < 0 or detail_limit > MAX_DETAIL_BATCH:
        raise ValueError(f"detail_limit must be between 0 and {MAX_DETAIL_BATCH}")

    filters = _parse_filters(query_filters)
    client = _client()
    by_token: dict[str, dict[str, Any]] = {}
    search_audit = []
    total_raw_results = 0
    stopped_on_rate_limit = False
    stopped_after_api_error = False
    stop_reason: Optional[str] = None

    for term in normalized_terms:
        try:
            response = client.search(
                category=category,
                city=city,
                districts=districts,
                query=filters,
                query_text=term,
            )
        except KenarAPIError as exc:
            search_audit.append({
                "query_text": term,
                "result": "failed",
                **_safe_error(exc),
            })
            stopped_after_api_error = True
            if exc.status_code == 429:
                stopped_on_rate_limit = True
            stop_reason = str(exc)
            # Do not spend more quota on later terms after an upstream/auth/network failure.
            break
        posts = response.get("posts") or []
        total_raw_results += len(posts)
        valid_count = 0
        for post in posts:
            if not isinstance(post, dict):
                continue
            token = post.get("token")
            if not isinstance(token, str) or not token.strip():
                continue
            valid_count += 1
            if token not in by_token:
                by_token[token] = {
                    "summary": summarize_post(post),
                    "matched_queries": [term],
                }
            elif term not in by_token[token]["matched_queries"]:
                by_token[token]["matched_queries"].append(term)
        search_audit.append({
            "query_text": term,
            "result": "success",
            "result_count": len(posts),
            "valid_token_count": valid_count,
        })

    unique_tokens = list(by_token.keys())
    details = []
    detail_errors = []
    detail_tokens = unique_tokens[:detail_limit]
    for token in detail_tokens:
        try:
            details.append(client.get_post(token))
        except KenarAPIError as exc:
            detail_errors.append({"token": token, **_safe_error(exc)})
            stopped_after_api_error = True
            if exc.status_code == 429:
                stopped_on_rate_limit = True
            stop_reason = str(exc)
            break

    return {
        "search_audit": search_audit,
        "coverage": {
            "requested_terms": normalized_terms,
            "successful_search_requests": sum(1 for item in search_audit if item.get("result") == "success"),
            "attempted_search_requests": len(search_audit),
            "raw_result_rows_including_overlap": total_raw_results,
            "unique_tokens": len(unique_tokens),
            "finder_cap_per_request": 100,
            "pagination_available": False,
            "details_requested": len(detail_tokens),
            "details_returned": len(details),
            "stopped_after_rate_limit": stopped_on_rate_limit,
            "stopped_after_api_error": stopped_after_api_error,
            "stop_reason": stop_reason,
        },
        "posts": [
            {
                **entry["summary"],
                "matched_queries": entry["matched_queries"],
            }
            for entry in by_token.values()
        ],
        "details": details,
        "detail_errors": detail_errors,
        "limitations": [
            "Finder returns published listings only.",
            "One request returns at most 100 results and has no cursor pagination.",
            "Search terms increase API quota use; this response does not imply full-market coverage.",
            "The public Finder does not expose private or deleted listing data.",
        ],
    }


@mcp.tool()
def divar_get_public_post(token: str) -> dict[str, Any]:
    """Fetch public details for a listing token; requires GET_POST permission."""
    try:
        return _client().get_post(token)
    except (KenarAPIError, ValueError) as exc:
        raise RuntimeError(str(exc)) from None


@mcp.tool()
def divar_get_public_posts_details(tokens: list[str]) -> dict[str, Any]:
    """Fetch public details for up to 10 listing tokens; stops immediately on HTTP 429."""
    if not isinstance(tokens, list) or not tokens:
        raise ValueError("tokens must be a non-empty list")
    if len(tokens) > MAX_DETAIL_BATCH:
        raise ValueError(f"at most {MAX_DETAIL_BATCH} tokens are allowed per call")
    clean_tokens = []
    for token in tokens:
        if not isinstance(token, str) or not token.strip():
            raise ValueError("every token must be a non-empty string")
        if token.strip() not in clean_tokens:
            clean_tokens.append(token.strip())
    client = _client()
    posts = []
    errors = []
    stopped_after_api_error = False
    for token in clean_tokens:
        try:
            posts.append(client.get_post(token))
        except KenarAPIError as exc:
            errors.append({"token": token, **_safe_error(exc)})
            stopped_after_api_error = True
            # A failed credential, permission, transport, or quota check affects the batch.
            break
    return {
        "requested": len(clean_tokens),
        "returned": len(posts),
        "stopped_after_api_error": stopped_after_api_error,
        "errors": errors,
        "posts": posts,
    }


class BearerGate:
    """Constant-time Bearer auth and explicit CORS preflight handling."""

    def __init__(self, app: Any, allowed_origins: list[str]) -> None:
        self.app = app
        self.allowed_origins = set(allowed_origins)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()
        if method == "OPTIONS":
            origin = next(
                (value.decode("latin-1") for key, value in scope.get("headers", []) if key.lower() == b"origin"),
                "",
            )
            if origin not in self.allowed_origins:
                await self._reject(send, 403, "Origin not allowed")
                return
            await send({
                "type": "http.response.start",
                "status": 204,
                "headers": [
                    (b"access-control-allow-origin", origin.encode("latin-1")),
                    (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
                    (b"access-control-allow-headers", b"accept, authorization, content-type, cache-control, mcp-protocol-version, mcp-session-id, last-event-id"),
                    (b"access-control-max-age", b"600"),
                    (b"vary", b"Origin"),
                    (b"cache-control", b"no-store"),
                ],
            })
            await send({"type": "http.response.body", "body": b""})
            return
        if path == "/health" and method == "GET":
            missing = [
                key for key in ("KENAR_API_KEY", "MCP_ACCESS_TOKEN")
                if not os.getenv(key, "").strip()
            ]
            status = 503 if missing else 200
            payload = {"status": "not_ready", "missing": missing} if missing else {"status": "ok"}
            body = json.dumps(payload).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"cache-control", b"no-store"),
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        origin = headers.get(b"origin", b"").decode("latin-1")
        if origin and origin not in self.allowed_origins:
            await self._reject(send, 403, "Origin not allowed")
            return

        expected = os.getenv("MCP_ACCESS_TOKEN", "")
        if not expected:
            await self._reject(send, 503, "MCP_ACCESS_TOKEN is not configured")
            return
        authorization = headers.get(b"authorization", b"").decode("latin-1")
        supplied = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
        if not supplied or not secrets.compare_digest(supplied, expected):
            await self._reject(send, 401, "Unauthorized")
            return

        async def send_with_cors(message: dict[str, Any]) -> None:
            if origin and message.get("type") == "http.response.start":
                response_headers = list(message.get("headers", []))
                response_headers = [
                    (key, value) for key, value in response_headers
                    if key.lower() not in {b"access-control-allow-origin", b"vary"}
                ]
                response_headers.extend([
                    (b"access-control-allow-origin", origin.encode("latin-1")),
                    (b"vary", b"Origin"),
                ])
                message = {**message, "headers": response_headers}
            await send(message)

        await self.app(scope, receive, send_with_cors)

    @staticmethod
    async def _reject(send: Any, status: int, message: str) -> None:
        body = json.dumps({"error": message}).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"cache-control", b"no-store"),
            ],
        })
        await send({"type": "http.response.body", "body": body})


def _build_app() -> Any:
    public_host = (
        os.getenv("PUBLIC_HOST", "").strip()
        or os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    )
    if not public_host:
        raise RuntimeError(
            "Set PUBLIC_HOST or deploy on Render with RENDER_EXTERNAL_HOSTNAME available"
        )
    allowed_origins = [
        item.strip()
        for item in os.getenv(
            "ALLOWED_ORIGINS",
            "https://chatgpt.com,https://chat.openai.com",
        ).split(",")
        if item.strip()
    ]
    security = TransportSecuritySettings(
        allowed_hosts=[public_host, f"{public_host}:*"],
        allowed_origins=allowed_origins,
    )
    return BearerGate(
        mcp.streamable_http_app(transport_security=security),
        allowed_origins=allowed_origins,
    )


app = _build_app()
