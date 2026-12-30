"""Safe, bounded REST adapter for the public Divar Kenar Finder and Assets APIs."""
from __future__ import annotations

import json
import os
import time
from typing import Any, Mapping, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

BASE_URL = os.getenv("KENAR_API_BASE_URL", "https://open-api.divar.ir").rstrip("/")
MAX_FINDER_RESULTS = 100
MAX_QUERY_TEXT_LENGTH = 128
ALLOWED_FILTERS = {
    "brand_model", "credit", "only_with_parking", "production_year",
    "rent", "rooms", "size", "usage",
}


class KenarAPIError(RuntimeError):
    """Sanitized upstream API error; never stores or prints credentials."""

    def __init__(
        self,
        status_code: Optional[int],
        message: str,
        retry_after: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


class KenarFinderClient:
    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout: float = 20.0,
        retries: int = 1,
    ) -> None:
        key = api_key or os.getenv("KENAR_API_KEY")
        if not key or not key.strip():
            raise ValueError("KENAR_API_KEY is not configured on the server")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if retries < 0 or retries > 2:
            raise ValueError("retries must be between 0 and 2")
        if not BASE_URL.startswith("https://"):
            raise ValueError("KENAR_API_BASE_URL must use HTTPS")
        self._api_key = key.strip()
        self._timeout = timeout
        self._retries = retries

    @staticmethod
    def _validate_query(query: Optional[Mapping[str, Any]]) -> Optional[dict[str, Any]]:
        if query is None:
            return None
        if not isinstance(query, Mapping):
            raise ValueError("query filters must be an object")
        unknown = set(query) - ALLOWED_FILTERS
        if unknown:
            raise ValueError(f"Unsupported Finder query fields: {', '.join(sorted(unknown))}")

        normalized: dict[str, Any] = {}
        for key, value in query.items():
            if key in {"size", "production_year", "rent", "credit", "usage"}:
                if not isinstance(value, Mapping):
                    raise ValueError(f"{key} must be a range object with min/max")
                bad_keys = set(value) - {"min", "max"}
                if bad_keys:
                    raise ValueError(f"{key} range supports only min and max")
                bounds: dict[str, str] = {}
                for bound in ("min", "max"):
                    candidate = value.get(bound)
                    if candidate is not None:
                        if isinstance(candidate, bool) or not str(candidate).strip():
                            raise ValueError(f"{key}.{bound} must be numeric")
                        try:
                            number = float(candidate)
                        except (TypeError, ValueError):
                            raise ValueError(f"{key}.{bound} must be numeric") from None
                        if number < 0:
                            raise ValueError(f"{key}.{bound} cannot be negative")
                        bounds[bound] = str(candidate)
                if "min" in bounds and "max" in bounds and float(bounds["min"]) > float(bounds["max"]):
                    raise ValueError(f"{key}.min cannot exceed {key}.max")
                normalized[key] = bounds
            elif key in {"rooms", "brand_model"}:
                if not isinstance(value, list) or not value:
                    raise ValueError(f"{key} must be a non-empty list")
                if not all(isinstance(item, str) and item.strip() for item in value):
                    raise ValueError(f"{key} values must be non-empty strings")
                normalized[key] = [item.strip() for item in value]
            elif key == "only_with_parking":
                if not isinstance(value, bool):
                    raise ValueError("only_with_parking must be boolean")
                normalized[key] = value
        return normalized

    def _request(
        self,
        method: str,
        path: str,
        body: Optional[Mapping[str, Any]] = None,
    ) -> dict[str, Any]:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("API path must be a relative absolute-path reference")
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Accept": "application/json", "X-API-Key": self._api_key}
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method.upper())

        for attempt in range(self._retries + 1):
            try:
                with urlopen(request, timeout=self._timeout) as response:
                    raw = response.read()
                break
            except HTTPError as exc:
                status = int(exc.code)
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if status == 401:
                    message = "Kenar rejected the API key (HTTP 401). Check the key and app status."
                elif status == 403:
                    message = "Kenar denied this operation (HTTP 403). Check the app permission/scope."
                elif status == 429:
                    message = "Kenar rate limit reached (HTTP 429). Stop requests and check the app quota."
                else:
                    message = f"Kenar API returned HTTP {status}."
                # Never retry 429 or client errors. Only bounded retry for upstream 5xx.
                if status >= 500 and attempt < self._retries:
                    time.sleep(min(0.5 * (2 ** attempt), 2.0))
                    continue
                raise KenarAPIError(status, message, retry_after=retry_after) from None
            except (URLError, TimeoutError):
                if attempt < self._retries:
                    time.sleep(min(0.5 * (2 ** attempt), 2.0))
                    continue
                raise KenarAPIError(None, "Could not reach the Kenar API or the request timed out.") from None
        else:
            raise KenarAPIError(None, "Kenar API request failed after bounded retries.")

        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise KenarAPIError(None, "Kenar returned a non-JSON response.") from None
        if not isinstance(result, dict):
            raise KenarAPIError(None, "Kenar returned an unexpected response shape.")
        return result

    def get_asset(
        self,
        resource: str,
        *,
        city_slug: Optional[str] = None,
        category_slug: Optional[str] = None,
    ) -> dict[str, Any]:
        """Get live taxonomy/schema assets from the documented public Assets API."""
        routes = {
            "categories": "/v1/open-platform/assets/category",
            "cities": "/v1/open-platform/assets/city",
            "districts": "/v1/open-platform/assets/district",
            "permissions": "/v1/open-platform/assets/permission",
            "oauth_scopes": "/v1/open-platform/assets/oauth-scope",
        }
        if resource == "submit_schema":
            if not category_slug or not category_slug.strip():
                raise ValueError("category_slug is required for submit_schema")
            if city_slug:
                raise ValueError("city_slug is not valid for submit_schema")
            path = f"/v1/open-platform/assets/submit-schema/{quote(category_slug.strip(), safe='')}"
        else:
            if resource not in routes:
                raise ValueError("resource must be one of: categories, cities, districts, permissions, oauth_scopes, submit_schema")
            if category_slug:
                raise ValueError("category_slug is only valid for submit_schema")
            if city_slug and resource != "districts":
                raise ValueError("city_slug is only valid when resource='districts'")
            path = routes[resource]
            if city_slug:
                path += "?" + urlencode({"city_slug": city_slug})
        return self._request("GET", path)

    def get_taxonomy(self, resource: str, city_slug: Optional[str] = None) -> dict[str, Any]:
        """Backward-compatible taxonomy method."""
        return self.get_asset(resource, city_slug=city_slug)

    def search(
        self,
        *,
        category: str,
        city: str,
        districts: Optional[list[str]] = None,
        query: Optional[Mapping[str, Any]] = None,
        query_text: Optional[str] = None,
    ) -> dict[str, Any]:
        if not isinstance(category, str) or not category.strip():
            raise ValueError("category must be a verified Kenar category slug")
        if not isinstance(city, str) or not city.strip():
            raise ValueError("city must be a verified Kenar city slug")
        if districts is not None and (
            not isinstance(districts, list)
            or not all(isinstance(item, str) and item.strip() for item in districts)
        ):
            raise ValueError("districts must be a list of non-empty verified district slugs")
        if query_text is not None:
            if not isinstance(query_text, str) or len(query_text) > MAX_QUERY_TEXT_LENGTH:
                raise ValueError("query_text must be a string of at most 128 characters")
            query_text = query_text.strip()
        filters = self._validate_query(query)

        payload: dict[str, Any] = {"category": category.strip(), "city": city.strip()}
        if districts:
            payload["districts"] = [item.strip() for item in districts]
        if filters:
            payload["query"] = filters
        if query_text:
            payload["query_text"] = query_text

        result = self._request("POST", "/v2/open-platform/finder/post", payload)
        posts = result.get("posts")
        if posts is not None and not isinstance(posts, list):
            raise KenarAPIError(None, "Kenar response field 'posts' is not a list.")
        if isinstance(posts, list) and len(posts) > MAX_FINDER_RESULTS:
            result["posts"] = posts[:MAX_FINDER_RESULTS]
            result["finder_result_truncated_to_documented_cap"] = True
        return result

    def get_post(self, token: str) -> dict[str, Any]:
        if not isinstance(token, str) or not token.strip():
            raise ValueError("post token is required")
        safe_token = quote(token.strip(), safe="")
        return self._request("GET", f"/v1/open-platform/finder/post/{safe_token}")

    def check_connection(self) -> dict[str, Any]:
        """One low-cost, read-only API check; success confirms key access to Assets."""
        result = self.get_asset("categories")
        categories = result.get("categories")
        if not isinstance(categories, list):
            raise KenarAPIError(None, "Kenar categories response had an unexpected shape.")
        return {
            "authorized": True,
            "test_endpoint": "GET /v1/open-platform/assets/category",
            "category_count": len(categories),
            "note": "This verifies API-key access to Assets, not SEARCH_POST or GET_POST permissions.",
        }


def summarize_post(post: Mapping[str, Any]) -> dict[str, Any]:
    """Return a stable public-field summary without inventing missing values."""
    real_estate = post.get("real_estate_fields")
    real_estate = real_estate if isinstance(real_estate, Mapping) else {}
    return {
        "token": post.get("token"),
        "title": post.get("title"),
        "category": post.get("category"),
        "city": post.get("city"),
        "last_modified_at": post.get("last_modified_at"),
        "price": post.get("price"),
        "size_m2": real_estate.get("size"),
        "year": real_estate.get("year"),
        "rooms": real_estate.get("rooms"),
        "floor": real_estate.get("floor"),
        "has_elevator": real_estate.get("has_elevator"),
        "has_parking": real_estate.get("has_parking"),
        "rent": real_estate.get("rent"),
        "credit": real_estate.get("credit"),
    }
