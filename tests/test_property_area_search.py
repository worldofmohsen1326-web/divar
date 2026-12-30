import os

import pytest

os.environ.setdefault("PUBLIC_HOST", "test-mcp.example")
os.environ.setdefault("KENAR_API_KEY", "unit-test-key")
os.environ.setdefault("MCP_ACCESS_TOKEN", "unit-test-token")

import server
from kenar_client import KenarAPIError


class FakeClient:
    def __init__(self):
        self.search_calls = []
        self.detail_calls = []

    def search(self, **kwargs):
        self.search_calls.append(kwargs)
        term = kwargs.get("query_text")
        if term == "مهرجو":
            return {"posts": [
                {"token": "A", "title": "ملک A", "real_estate_fields": {"size": 75}},
                {"token": "B", "title": "ملک B"},
            ]}
        return {"posts": [
            {"token": "A", "title": "ملک A", "real_estate_fields": {"size": 75}},
            {"token": "C", "title": "ملک C", "real_estate_fields": {"size": 80}},
        ]}

    def get_post(self, token):
        self.detail_calls.append(token)
        return {"token": token, "state": "PUBLISHED", "first_published_at": "2026-12-01T10:00:00Z"}


def test_area_search_deduplicates_tokens_and_fetches_only_requested_details(monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(server, "_client", lambda: fake)

    result = server.divar_search_property_area(
        category="apartment-sell",
        city="tehran",
        search_terms=["خشی", "مهرجو", "خشی"],
        districts=["tehran-no"],
        query_filters='{"size":{"min":70,"max":90}}',
        detail_limit=2,
    )

    assert len(fake.search_calls) == 2
    assert result["coverage"]["attempted_search_requests"] == 2
    assert result["coverage"]["raw_result_rows_including_overlap"] == 4
    assert result["coverage"]["unique_tokens"] == 3
    assert result["coverage"]["details_returned"] == 2
    assert [item["token"] for item in result["details"]] == ["A", "C"]
    assert result["posts"][0]["matched_queries"] == ["خشی", "مهرجو"]


def test_area_search_caps_terms_and_detail_requests(monkeypatch):
    monkeypatch.setattr(server, "_client", lambda: FakeClient())
    with pytest.raises(ValueError, match="at most 5"):
        server.divar_search_property_area(
            category="apartment-sell",
            city="tehran",
            search_terms=["a", "b", "c", "d", "e", "f"],
        )
    with pytest.raises(ValueError, match="detail_limit"):
        server.divar_search_property_area(
            category="apartment-sell",
            city="tehran",
            search_terms=["خشی"],
            detail_limit=11,
        )


def test_area_search_stops_after_rate_limit(monkeypatch):
    class RateLimitedClient(FakeClient):
        def search(self, **kwargs):
            self.search_calls.append(kwargs)
            raise KenarAPIError(429, "Rate limited", retry_after="60")

    fake = RateLimitedClient()
    monkeypatch.setattr(server, "_client", lambda: fake)
    result = server.divar_search_property_area(
        category="apartment-sell",
        city="tehran",
        search_terms=["خشی", "مهرجو", "مستوفی"],
    )
    assert len(fake.search_calls) == 1
    assert result["coverage"]["stopped_after_rate_limit"] is True
    assert result["coverage"]["attempted_search_requests"] == 1



def test_area_search_stops_on_permission_error_without_burning_more_requests(monkeypatch):
    class ForbiddenClient(FakeClient):
        def search(self, **kwargs):
            self.search_calls.append(kwargs)
            raise KenarAPIError(403, "Permission denied")

    fake = ForbiddenClient()
    monkeypatch.setattr(server, "_client", lambda: fake)
    result = server.divar_search_property_area(
        category="apartment-sell",
        city="tehran",
        search_terms=["خشی", "مهرجو", "مستوفی"],
    )
    assert len(fake.search_calls) == 1
    assert result["coverage"]["stopped_after_api_error"] is True
    assert result["coverage"]["stopped_after_rate_limit"] is False
    assert "Permission denied" in result["coverage"]["stop_reason"]


def test_public_details_batch_stops_after_first_api_error(monkeypatch):
    class ForbiddenDetailClient(FakeClient):
        def get_post(self, token):
            self.detail_calls.append(token)
            raise KenarAPIError(403, "GET_POST permission missing")

    fake = ForbiddenDetailClient()
    monkeypatch.setattr(server, "_client", lambda: fake)
    result = server.divar_get_public_posts_details(["A", "B", "C"])
    assert fake.detail_calls == ["A"]
    assert result["stopped_after_api_error"] is True
    assert result["returned"] == 0
