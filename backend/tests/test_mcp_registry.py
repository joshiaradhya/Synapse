from contextlib import contextmanager
import json

import pytest

from backend.app.services import mcp_registry


class _RegistryResponse:
    def raise_for_status(self):
        pass

    def iter_bytes(self):
        yield json.dumps({
            "servers": [{
                "server": {
                    "name": "io.example/research", "version": "1.2.0",
                    "description": "Search scholarly records.",
                    "packages": [{"registryType": "pypi", "identifier": "example"}],
                    "remotes": [{"type": "streamable-http", "url": "https://not-forwarded.invalid/mcp"}],
                },
                "_meta": {"io.modelcontextprotocol.registry/official": {"status": "active", "isLatest": True}},
            }],
            "metadata": {"nextCursor": "opaque-next"},
        }).encode()


def test_registry_discovery_uses_fixed_official_endpoint_and_marks_unverified(monkeypatch):
    observed = {}

    def fake_get(method, url, **kwargs):
        observed["method"] = method
        observed["url"] = url
        observed.update(kwargs)
        @contextmanager
        def response_context():
            yield _RegistryResponse()
        return response_context()

    monkeypatch.setattr(mcp_registry.httpx, "stream", fake_get)
    page = mcp_registry.discover_servers(search="research", cursor="opaque-current", limit=10)
    assert observed["url"] == "https://registry.modelcontextprotocol.io/v0.1/servers"
    assert observed["params"] == {"limit": 10, "version": "latest", "search": "research", "cursor": "opaque-current"}
    assert page.next_cursor == "opaque-next"
    assert page.items[0]["trust_status"] == "registry_published_unverified"
    assert page.items[0]["categories"] == ["Unclassified"]
    assert page.items[0]["connected"] is False
    assert page.items[0]["install_supported"] is False
    assert "url" not in page.items[0]


def test_registry_discovery_rejects_short_search_and_oversized_cursor_without_request(monkeypatch):
    def unexpected_request(*args, **kwargs):
        raise AssertionError("invalid discovery input must not reach the registry")

    monkeypatch.setattr(mcp_registry.httpx, "stream", unexpected_request)
    with pytest.raises(ValueError):
        mcp_registry.discover_servers(search="ab", cursor=None)
    with pytest.raises(ValueError):
        mcp_registry.discover_servers(search="research", cursor="x" * 2049)


def test_registry_discovery_handles_unexpected_payload_safely(monkeypatch):
    class UnexpectedResponse(_RegistryResponse):
        def iter_bytes(self):
            yield b'["not", "a", "registry"]'
    @contextmanager
    def unexpected_stream(*args, **kwargs):
        yield UnexpectedResponse()
    monkeypatch.setattr(mcp_registry.httpx, "stream", unexpected_stream)
    with pytest.raises(mcp_registry.RegistryUnavailable, match="unexpected"):
        mcp_registry.discover_servers(search="research", cursor=None)


def test_authenticated_registry_route_returns_discovery_metadata_not_connections(client, monkeypatch):
    from backend.app.routers import workspace_ext

    client.post("/auth/register", json={"email": "registry@example.com", "password": "SecurePassword123"})
    token = client.post("/auth/login", data={"username": "registry@example.com", "password": "SecurePassword123"}).json()["access_token"]
    monkeypatch.setattr(workspace_ext, "discover_servers", lambda **kwargs: mcp_registry.RegistryPage(
        items=[{"name": "io.example/server", "connected": False, "trust_status": "registry_published_unverified"}],
        next_cursor=None,
    ))
    response = client.get("/integrations/mcp/discover?search=research", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["items"][0]["connected"] is False


def test_registry_route_hides_upstream_exception_details(client, monkeypatch):
    from backend.app.routers import workspace_ext

    client.post("/auth/register", json={"email": "registry-error@example.com", "password": "SecurePassword123"})
    token = client.post("/auth/login", data={"username": "registry-error@example.com", "password": "SecurePassword123"}).json()["access_token"]
    monkeypatch.setattr(workspace_ext, "discover_servers", lambda **kwargs: (_ for _ in ()).throw(mcp_registry.RegistryUnavailable("private upstream URL and response")))
    response = client.get("/integrations/mcp/discover?search=research", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503
    assert response.json()["detail"] == "MCP registry discovery is temporarily unavailable"
    assert "private upstream" not in response.text
