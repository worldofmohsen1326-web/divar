import json
from unittest.mock import patch

import pytest

from kenar_client import KenarFinderClient


class FakeResponse:
    def __init__(self, value):
        self.payload = json.dumps(value).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def test_tehran_district_taxonomy_path_and_api_key_header():
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = {k.lower(): v for k, v in request.header_items()}
        return FakeResponse({"districts": [{"slug": "tehran-no", "display": "تهران‌نو"}]})

    with patch("kenar_client.urlopen", side_effect=fake_urlopen):
        result = KenarFinderClient(api_key="unit-test-key").get_taxonomy(
            "districts", city_slug="tehran"
        )

    assert captured["url"].endswith("/v1/open-platform/assets/district?city_slug=tehran")
    assert captured["headers"]["x-api-key"] == "unit-test-key"
    assert result["districts"][0]["slug"] == "tehran-no"


def test_taxonomy_rejects_unknown_resources_and_invalid_city_slug_use():
    client = KenarFinderClient(api_key="unit-test-key")
    with pytest.raises(ValueError, match="resource must be one of"):
        client.get_taxonomy("users")
    with pytest.raises(ValueError, match="only valid"):
        client.get_taxonomy("cities", city_slug="tehran")
