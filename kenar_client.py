"""Minimal client for Divar Kenar public Finder API."""
from __future__ import annotations

import json
import os
from typing import Any, Mapping, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://open-api.divar.ir"


class KenarAPIError(RuntimeError):
    def __init__(self, status_code: Optional[int], message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


class KenarFinderClient:
    def __init__(self, api_key: Optional[str] = None, timeout: float = 20.0) -> None:
        key = api_key or os.getenv("KENAR_API_KEY")
        if not key or not key.strip():
            raise ValueError("KENAR_API_KEY is not configured on the server")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self._api_key = key.strip()
        self._timeout = timeout

    def _request(self, method: str, path: str, body: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Accept": "application/json", "X-API-Key": self._api_key}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=self._timeout) as response:
                raw = response.read()
        except HTTPError as exc:
            status = int(exc.code)
            if status == 401:
                msg = "Kenar rejected the API key (HTTP 401). Check the key and app status."
            elif status == 403:
                msg = "Kenar denied this operation (HTTP 403). Check SEARCH_POST/GET_POST app permissions."
            elif status == 429:
                msg = "Kenar rate limit reached (HTTP 429). Stop requests and check the app quota."
            else:
                msg = f"Kenar API returned HTTP {status}."
            raise KenarAPIError(status, msg) from None
        except URLError:
            raise KenarAPIError(None, "Could not reach the Kenar API. Check server networking.") from None
        except TimeoutError:
            raise KenarAPIError(None, "Kenar API request timed out.") from None

        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise KenarAPIError(None, "Kenar returned a non-JSON response.") from None
        if not isinstance(result, dict):
            raise KenarAPIError(None, "Kenar returned an unexpected response shape.")
        return result

    def get_taxonomy(self, resource: str, city_slug: Optional[str] = None) -> dict[str, Any]:
        """Fetch public search taxonomy: categories, cities, or districts."""
        routes = {
            "categories": "/v1/open-platform/assets/category",
            "cities": "/v1/open-platform/assets/city",
            "districts": "/v1/open-platform/assets/district",
        }
        if resource not in routes:
            raise ValueError("resource must be one of: categories, cities, districts")
        if city_slug and resource != "districts":
            raise ValueError("city_slug is only valid when resource='districts'")
        path = routes[resource]
        if city_slug:
            path += "?" + urlencode({"city_slug": city_slug})
        return self._request("GET", path)

    def search(self, *, category: str, city: str, districts: Optional[list[str]] = None,
               query: Optional[Mapping[str, Any]] = None, query_text: Optional[str] = None) -> dict[str, Any]:
        if not category.strip() or not city.strip():
            raise ValueError("category and city are required")
        if query_text is not None and len(query_text) > 128:
            raise ValueError("query_text must be at most 128 characters")
        payload: dict[str, Any] = {"category": category, "city": city}
        if districts:
            payload["districts"] = districts
        if query:
            payload["query"] = dict(query)
        if query_text:
            payload["query_text"] = query_text
        result = self._request("POST", "/v2/open-platform/finder/post", payload)
        posts = result.get("posts")
        if posts is not None and not isinstance(posts, list):
            raise KenarAPIError(None, "Kenar response field 'posts' is not a list.")
        if isinstance(posts, list) and len(posts) > 100:
            result["posts"] = posts[:100]
        return result

    def get_post(self, token: str) -> dict[str, Any]:
        if not token or not token.strip():
            raise ValueError("post token is required")
        safe_token = quote(token.strip(), safe="")
        return self._request("GET", f"/v1/open-platform/finder/post/{safe_token}")
