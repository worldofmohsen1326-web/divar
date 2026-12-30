"""Smoke tests that import the actual MCP SDK and app module."""
import importlib


def test_server_imports_with_mcp_sdk_v2(monkeypatch):
    monkeypatch.setenv("PUBLIC_HOST", "divar-mcp-smoke.example")
    monkeypatch.setenv("KENAR_API_KEY", "unit-test-key")
    monkeypatch.setenv("MCP_ACCESS_TOKEN", "unit-test-token")
    module = importlib.import_module("server")
    module = importlib.reload(module)
    assert module.app is not None
    assert callable(module.divar_get_taxonomy)
    assert callable(module.divar_search_public_posts)
    assert callable(module.divar_get_public_post)
    assert callable(module.kenar_configuration_status)
