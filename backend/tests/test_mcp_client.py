from __future__ import annotations

import anyio
import httpx2
import pytest
from cryptography.fernet import Fernet
from mcp.server import MCPServer
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.services.mcp_client import (
    MCPClientSession,
    MCPConnectionError,
    MCPToolDefinition,
    validate_server_url,
)
from backend.app.models.mcp import MCPOAuthStoreEntry
from backend.app.services.mcp_oauth_store import SqlAlchemyMcpOAuthStore
from mcp.client.oauth import StoreKey
from cryptography.fernet import Fernet


def test_streamable_http_initializes_discovers_validates_and_invokes_local_server():
    server = MCPServer("synapse-mcp-test", version="1")

    @server.tool()
    def add(left: int, right: int) -> int:
        "Add two integers."
        return left + right

    @server.resource("test://synapse/context", name="Local context", description="A test resource")
    def context() -> str:
        return "resource contents are not fetched during discovery"

    @server.prompt()
    def explain(topic: str) -> str:
        "Explain a topic."
        return f"Explain {topic}."

    app = server.streamable_http_app(host="mcp.test")

    async def run():
        async with app.router.lifespan_context(app):
            http_client = httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="https://mcp.test",
                timeout=httpx2.Timeout(30.0, read=60.0),
            )
            async with await MCPClientSession.connect_http(
                "https://mcp.test/mcp",
                allowed_hosts={"mcp.test"},
                http_client=http_client,
            ) as session:
                tools = await session.list_tools()
                assert len(tools) == 1
                definition = tools[0]
                assert definition.name == "add"
                assert definition.description == "Add two integers."
                resources = await session.list_resources()
                prompts = await session.list_prompts()
                assert resources == [{
                    "name": "Local context",
                    "description": "A test resource", "mime_type": "text/plain",
                }]
                assert prompts == [{
                    "name": "explain", "description": "Explain a topic.",
                    "arguments": [{"name": "topic", "description": "", "required": True}],
                }]
                result = await session.call_tool("add", {"left": 2, "right": 3}, definition=definition)
                assert not result["is_error"]
                assert "5" in result["content"]
                with pytest.raises(ValueError, match="do not match"):
                    await session.call_tool("add", {"left": "2", "right": 3}, definition=definition)
            await http_client.aclose()

    anyio.run(run)


@pytest.mark.parametrize("url", [
    "http://mcp.test/mcp",
    "https://user:pass@mcp.test/mcp",
    "https://mcp.test/mcp?token=secret",
    "https://127.0.0.1/mcp",
    "https://not-allowlisted.test/mcp",
])
def test_server_url_rejects_unsafe_or_unallowlisted_targets(url):
    with pytest.raises(ValueError):
        validate_server_url(url, allowed_hosts={"mcp.test"})


def test_external_schema_references_are_rejected_before_validation():
    from mcp.types import Tool

    tool = Tool(name="lookup", input_schema={"type": "object", "$ref": "https://unsafe.test/schema"})
    with pytest.raises(MCPConnectionError, match="external references"):
        MCPToolDefinition.from_sdk(tool)


def test_stdio_fails_closed_without_os_sandbox():
    async def run():
        with pytest.raises(MCPConnectionError, match="operator sandbox"):
            await MCPClientSession.connect_stdio("untrusted")

    anyio.run(run)


def test_oauth_store_uses_encryption_and_compare_and_set():
    from sqlalchemy.pool import StaticPool

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    MCPOAuthStoreEntry.__table__.create(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    key = Fernet.generate_key().decode("ascii")
    store = SqlAlchemyMcpOAuthStore(sessions, key)
    oauth_key = StoreKey(kind="pending_authorization", id="test-state")
    secret = '{"access_token":"do-not-store-plaintext"}'

    async def run():
        assert await store.get(oauth_key) is None
        assert await store.compare_and_set(oauth_key, None, secret, 60)
        assert await store.get(oauth_key) == secret
        assert not await store.compare_and_set(oauth_key, None, "replacement", 60)
        assert await store.compare_and_set(oauth_key, secret, None, None)
        assert await store.get(oauth_key) is None

    anyio.run(run)
    with sessions() as db:
        assert db.query(MCPOAuthStoreEntry).count() == 0
    engine.dispose()


def test_tool_approval_context_is_encrypted_and_keeps_legacy_argument_reads():
    from backend.app.services.mcp_tool_approval import (
        decrypt_approval_payload,
        decrypt_arguments,
        encrypt_approval_context,
        encrypt_arguments,
    )
    from backend.app.config import settings

    original_key = settings.mcp_credential_encryption_key
    key = Fernet.generate_key().decode("ascii")
    settings.mcp_credential_encryption_key = key
    try:
        arguments = {"query": "private request"}
        messages = [{"role": "user", "content": "Find an assignment."}]
        ciphertext = encrypt_approval_context(
            arguments, messages=messages, model_tool_name="synapse_mcp_1_lookup",
        )
        assert "private request" not in ciphertext
        assert decrypt_arguments(ciphertext) == arguments
        payload = decrypt_approval_payload(ciphertext)
        assert payload["messages"] == messages
        assert payload["model_tool_name"] == "synapse_mcp_1_lookup"
        legacy = encrypt_arguments(arguments)
        assert decrypt_arguments(legacy) == arguments
        with pytest.raises(ValueError, match="supported size"):
            encrypt_approval_context({"payload": "x" * 65_000}, messages=messages, model_tool_name="lookup")
    finally:
        settings.mcp_credential_encryption_key = original_key


def test_mcp_connections_are_user_scoped_and_require_allowlisted_oauth_setup(client, monkeypatch):
    from types import SimpleNamespace

    from backend.app.config import settings
    import backend.app.routers.mcp as mcp_router

    class FakeUserAuth:
        async def start_authorization(self, *, session_id, data):
            assert session_id
            return SimpleNamespace(url="https://issuer.test/authorize")

    class FakeOAuthApp:
        def auth(self, server_url, *, user_id):
            assert user_id.isdigit()
            return FakeUserAuth()

    monkeypatch.setattr(mcp_router, "get_mcp_oauth_app", lambda: FakeOAuthApp())
    monkeypatch.setattr(settings, "mcp_allowed_hosts", "mcp.test")
    monkeypatch.setattr(settings, "mcp_egress_proxy_url", "http://proxy.test")
    monkeypatch.setattr(settings, "mcp_credential_encryption_key", Fernet.generate_key().decode("ascii"))

    def token(email):
        client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
        login = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
        assert login.status_code == 200
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    owner_headers = token("mcp-owner@example.com")
    other_headers = token("mcp-other@example.com")
    created = client.post("/integrations/mcp/connections", headers=owner_headers, json={
        "name": "Local test", "server_url": "https://mcp.test/mcp",
    })
    assert created.status_code == 202
    connection_id = created.json()["id"]
    assert created.json()["authorization_url"] == "https://issuer.test/authorize"
    assert client.get("/integrations/mcp/connections", headers=owner_headers).json()[0]["id"] == connection_id
    duplicate = client.post("/integrations/mcp/connections", headers=owner_headers, json={
        "name": "Duplicate", "server_url": "https://mcp.test/mcp",
    })
    assert duplicate.status_code == 409
    assert client.get(f"/integrations/mcp/connections/{connection_id}/tools", headers=other_headers).status_code == 404

    unlisted = client.post("/integrations/mcp/connections", headers=owner_headers, json={
        "name": "Not allowed", "server_url": "https://other.test/mcp",
    })
    assert unlisted.status_code == 422


def test_capability_discovery_is_user_scoped_and_does_not_return_resource_uris(client, db_session, monkeypatch):
    import backend.app.routers.mcp as mcp_router
    from backend.app.models.mcp import MCPConnection
    from backend.app.models.user import User
    from backend.app.config import settings

    owner_email = "mcp-capability-owner@example.com"
    other_email = "mcp-capability-other@example.com"
    owner_headers = _auth_for_client(client, owner_email)
    other_headers = _auth_for_client(client, other_email)
    owner = db_session.scalar(select(User).where(User.email == owner_email))
    connection = MCPConnection(
        user_id=owner.id, name="Capability server", server_url="https://mcp.test/mcp", status="connected",
    )
    db_session.add(connection)
    db_session.commit()
    connection_id = connection.id

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def list_resources(self):
            return [{"name": "safe name", "description": "bounded metadata", "mime_type": "text/plain"}]

        async def list_prompts(self):
            return [{"name": "summarize", "description": "A prompt", "arguments": []}]

    class FakeOAuth:
        def auth(self, *args, **kwargs):
            return object()

    class FakeMCPClient:
        @classmethod
        async def connect_http(cls, *args, **kwargs):
            return FakeSession()

    monkeypatch.setattr(mcp_router, "MCPClientSession", FakeMCPClient)
    monkeypatch.setattr(mcp_router, "get_mcp_oauth_app", lambda: FakeOAuth())
    monkeypatch.setattr(settings, "mcp_allowed_hosts", "mcp.test")

    assert client.get(f"/integrations/mcp/connections/{connection_id}/capabilities", headers=other_headers).status_code == 404
    response = client.get(f"/integrations/mcp/connections/{connection_id}/capabilities", headers=owner_headers)
    assert response.status_code == 200
    assert response.json() == {
        "resources": [{"name": "safe name", "description": "bounded metadata", "mime_type": "text/plain"}],
        "prompts": [{"name": "summarize", "description": "A prompt", "arguments": []}],
    }


def _auth_for_client(client, email: str) -> dict[str, str]:
    client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    login = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_stale_oauth_callback_cannot_reactivate_disconnected_connection(client, db_session, monkeypatch):
    from types import SimpleNamespace

    import backend.app.routers.mcp as mcp_router
    from backend.app.models.mcp import MCPConnection
    from backend.app.models.user import User

    email = "mcp-callback-race@example.com"
    client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    login = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    user = db_session.scalar(select(User).where(User.email == email))
    connection = MCPConnection(
        user_id=user.id, name="Disconnected", server_url="https://mcp.test/mcp", status="disconnected",
    )
    db_session.add(connection)
    db_session.commit()
    connection_id = connection.id
    deleted = []

    class FakeAuth:
        async def delete_tokens(self, *, revoke=True):
            deleted.append(revoke)
            return True

    class FakeOAuth:
        async def finish_authorization(self, *args, **kwargs):
            return SimpleNamespace(data={"connection_id": connection_id}, server_url="https://mcp.test/mcp")

        def auth(self, *args, **kwargs):
            return FakeAuth()

    monkeypatch.setattr(mcp_router, "get_mcp_oauth_app", lambda: FakeOAuth())
    response = client.get(
        "/integrations/mcp/oauth/issuer/callback?code=redacted&state=redacted",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert response.status_code == 409
    assert deleted == [True]
    db_session.expire_all()
    assert db_session.get(MCPConnection, connection_id).status == "disconnected"


def test_disconnect_preserves_tool_audit_and_denies_grants(client, db_session, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from backend.app.models.mcp import MCPConnection, MCPToolApproval, MCPToolExecution, MCPToolGrant
    from backend.app.models.user import User
    import backend.app.routers.mcp as mcp_router

    email = "mcp-disconnect@example.com"
    client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    login = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    token = login.json()["access_token"]
    user = db_session.scalar(select(User).where(User.email == email))
    connection = MCPConnection(user_id=user.id, name="Audited server", server_url="https://mcp.test/mcp", status="connected")
    db_session.add(connection)
    db_session.flush()
    grant = MCPToolGrant(user_id=user.id, connection_id=connection.id, tool_name="lookup", policy="allow")
    pending = MCPToolApproval(
        user_id=user.id, connection_id=connection.id, tool_name="lookup",
        encrypted_arguments="ciphertext", status="pending",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    completed = MCPToolApproval(
        user_id=user.id, connection_id=connection.id, tool_name="lookup",
        encrypted_arguments="ciphertext", status="completed", expires_at=datetime.now(timezone.utc),
    )
    db_session.add_all([grant, pending, completed])
    db_session.flush()
    db_session.add(MCPToolExecution(
        user_id=user.id, connection_id=connection.id, approval_id=completed.id,
        tool_name="lookup", status="completed",
    ))
    connection_id = connection.id
    db_session.commit()

    class FakeAuth:
        async def delete_tokens(self, *, revoke=True):
            assert revoke is True
            return False

    class FakeOAuth:
        def auth(self, *args, **kwargs):
            return FakeAuth()

    monkeypatch.setattr(mcp_router, "get_mcp_oauth_app", lambda: FakeOAuth())
    response = client.delete(
        f"/integrations/mcp/connections/{connection_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json() == {"status": "disconnected", "provider_revocation": "unconfirmed"}
    db_session.expire_all()
    assert db_session.get(MCPConnection, connection_id).status == "disconnected"
    assert db_session.query(MCPToolGrant).filter_by(connection_id=connection_id).one().policy == "deny"
    assert db_session.query(MCPToolExecution).filter_by(connection_id=connection_id).count() == 1
    assert db_session.query(MCPToolApproval).filter_by(connection_id=connection_id, status="denied").one().encrypted_arguments == "ERASED"
    assert db_session.query(MCPToolApproval).filter_by(connection_id=connection_id, status="denied").count() == 1
    assert db_session.query(MCPToolApproval).filter_by(connection_id=connection_id, status="completed").count() == 1
    history = client.get(
        f"/integrations/mcp/connections/{connection_id}/executions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert history.status_code == 200
    assert history.json()[0]["status"] == "completed"
    client.post("/auth/register", json={"email": "mcp-disconnect-other@example.com", "password": "SecurePassword123"})
    other_login = client.post("/auth/login", data={
        "username": "mcp-disconnect-other@example.com", "password": "SecurePassword123",
    })
    other_history = client.get(
        f"/integrations/mcp/connections/{connection_id}/executions",
        headers={"Authorization": f"Bearer {other_login.json()['access_token']}"},
    )
    assert other_history.status_code == 404
