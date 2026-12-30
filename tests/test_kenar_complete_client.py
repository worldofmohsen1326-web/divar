import io
import json
from urllib.error import HTTPError
from unittest.mock import patch

import pytest

from kenar_client import KenarAPIError, KenarFinderClient, summarize_post


class FakeResponse:
    def __init__(self, value):
        self.payload = json.dumps(value, ensure_ascii=False).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def test_search_sends_query_text_and_housing_filters_and_caps_results():
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["method"] = request.method
        captured["headers"] = {k.lower(): v for k, v in request.header_items()}
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse({"posts": [{"token": str(i)} for i in range(105)]})

    with patch("kenar_client.urlopen", side_effect=fake_urlopen):
        result = KenarFinderClient(api_key="unit-test-key").search(
            category="apartment-sell",
            city="tehran",
            districts=["tehran-no"],
            query_text="خیابان خشی",
            query={
                "size": {"min": 70, "max": 90},
                "production_year": {"min": 1380, "max": 1405},
                "rooms": ["دو"],
                "only_with_parking": True,
            },
        )

    assert captured["url"].endswith("/v2/open-platform/finder/post")
    assert captured["method"] == "POST"
    assert captured["headers"]["x-api-key"] == "unit-test-key"
    assert captured["payload"]["query_text"] == "خیابان خشی"
    assert captured["payload"]["districts"] == ["tehran-no"]
    assert captured["payload"]["query"]["size"] == {"min": "70", "max": "90"}
    assert len(result["posts"]) == 100
    assert result["finder_result_truncated_to_documented_cap"] is True


def test_taxonomy_uses_documented_city_slug_query_parameter():
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        return FakeResponse({"districts": [{"slug": "tehran-no", "display": "تهران‌نو"}]})

    with patch("kenar_client.urlopen", side_effect=fake_urlopen):
        result = KenarFinderClient(api_key="unit-test-key").get_asset(
            "districts", city_slug="tehran"
        )

    assert captured["url"].endswith("/v1/open-platform/assets/district?city_slug=tehran")
    assert result["districts"][0]["slug"] == "tehran-no"


def test_submit_schema_encodes_category_slug():
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        return FakeResponse({"properties": {"size": {"type": "integer"}}})

    with patch("kenar_client.urlopen", side_effect=fake_urlopen):
        KenarFinderClient(api_key="unit-test-key").get_asset(
            "submit_schema", category_slug="apartment sell"
        )

    assert captured["url"].endswith("/v1/open-platform/assets/submit-schema/apartment%20sell")


def test_unknown_filter_and_invalid_ranges_are_rejected_before_network():
    client = KenarFinderClient(api_key="unit-test-key")
    with pytest.raises(ValueError, match="Unsupported Finder query fields"):
        client.search(category="apartment-sell", city="tehran", query={"elevator": True})
    with pytest.raises(ValueError, match="cannot exceed"):
        client.search(
            category="apartment-sell",
            city="tehran",
            query={"size": {"min": 100, "max": 70}},
        )


def test_429_is_not_retried_and_retry_after_is_preserved():
    error = HTTPError(
        "https://open-api.divar.ir/test",
        429,
        "Too Many Requests",
        {"Retry-After": "60"},
        io.BytesIO(b""),
    )
    with patch("kenar_client.urlopen", side_effect=error) as mocked:
        with pytest.raises(KenarAPIError) as raised:
            KenarFinderClient(api_key="unit-test-key", retries=2).get_asset("categories")
    assert mocked.call_count == 1
    assert raised.value.status_code == 429
    assert raised.value.retry_after == "60"


def test_5xx_gets_one_bounded_retry():
    error = HTTPError(
        "https://open-api.divar.ir/test",
        503,
        "Service Unavailable",
        {},
        io.BytesIO(b""),
    )
    with patch("kenar_client.urlopen", side_effect=[error, FakeResponse({"categories": []})]) as mocked, patch("kenar_client.time.sleep"):
        result = KenarFinderClient(api_key="unit-test-key", retries=1).get_asset("categories")
    assert mocked.call_count == 2
    assert result == {"categories": []}


def test_public_post_token_is_url_encoded_and_summary_keeps_missing_values_empty():
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        return FakeResponse({"token": "abc/123", "first_published_at": "2026-01-01T00:00:00Z"})

    with patch("kenar_client.urlopen", side_effect=fake_urlopen):
        KenarFinderClient(api_key="unit-test-key").get_post("abc/123")

    assert captured["url"].endswith("/v1/open-platform/finder/post/abc%2F123")
    summary = summarize_post({
        "token": "X",
        "real_estate_fields": {"size": 75, "year": 1386, "has_elevator": True},
    })
    assert summary["size_m2"] == 75
    assert summary["year"] == 1386
    assert summary["has_elevator"] is True
    assert summary["rooms"] is None
