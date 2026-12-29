from __future__ import annotations

from uuid import uuid4

import httpx
from sqlalchemy import select

from backend.app.models.user import User
from backend.app.models.memory import LearningSignal
from backend.app.models.workspace_ext import UserSettings
from backend.app.services.ai_providers import OllamaProvider, ProviderUnavailable


def _token(client, email: str) -> str:
    client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    response = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    assert response.status_code == 200
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class _CapturingChat:
    def __init__(self):
        self.messages = []

    def complete(self, messages):
        self.messages = messages
        return "A provider-backed answer."


class _SemanticEmbeddings:
    def embed_texts(self, texts):
        vectors = []
        for value in texts:
            if value == "How does this bloom?":
                vectors.append([1.0, 0.0])
            elif "Orchid" in value:
                vectors.append([0.99, 0.1])
            else:
                vectors.append([0.0, 1.0])
        return vectors


def test_semantic_retrieval_ranks_by_embedding_and_stays_user_scoped(client, monkeypatch):
    import backend.app.routers.memory as memory_router

    owner = _token(client, "semantic-owner@example.com")
    other = _token(client, "semantic-other@example.com")
    wanted = client.post("/memory/", headers=_auth(owner), json={
        "title": "Orchid", "content": "A plant with seasonal flowers.", "category": "notes",
    }).json()
    client.post("/memory/", headers=_auth(other), json={
        "title": "Orchid private", "content": "Private garden notes.", "category": "notes",
    })
    monkeypatch.setattr(memory_router, "configured_embedding_provider", lambda *_: _SemanticEmbeddings())

    result = client.get("/memory/retrieve", headers=_auth(owner), params={
        "q": "How does this bloom?", "mode": "semantic",
    })
    assert result.status_code == 200
    assert result.json()["retrieval"]["method"] == "semantic"
    assert [item["memory"]["id"] for item in result.json()["items"]] == [wanted["id"]]
    assert result.json()["items"][0]["semantic_score"] > 0.95

    hybrid = client.get("/memory/retrieve", headers=_auth(owner), params={
        "q": "How does this bloom?", "mode": "hybrid",
    })
    assert hybrid.status_code == 200
    assert hybrid.json()["retrieval"]["method"] == "hybrid"
    assert hybrid.json()["items"][0]["memory"]["id"] == wanted["id"]


def test_semantic_retrieval_without_embeddings_fails_explicitly(client):
    token = _token(client, "semantic-unavailable@example.com")
    response = client.get("/memory/retrieve", headers=_auth(token), params={
        "q": "flowering season", "mode": "semantic",
    })
    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"].lower()


def test_ai_workspace_sends_only_current_users_memory_to_chat_provider(client, monkeypatch):
    import backend.app.routers.ai as ai_router

    owner = _token(client, "ai-owner@example.com")
    other = _token(client, "ai-other@example.com")
    client.post("/memory/", headers=_auth(owner), json={
        "title": "Orchid care", "content": "I prefer concise guidance about orchid care.", "category": "preference",
        "memory_kind": "preference", "importance": 0.9,
    })
    client.post("/memory/", headers=_auth(other), json={
        "title": "Orchid secret", "content": "This belongs to another account.", "category": "private",
    })
    chat = _CapturingChat()
    monkeypatch.setattr(ai_router, "configured_chat_provider", lambda *_: chat)

    response = client.post("/ai/chat", headers=_auth(owner), json={
        "conversation_id": str(uuid4()),
        "messages": [{"role": "user", "content": "orchid care"}],
        "include_memory": True,
    })
    assert response.status_code == 200
    assert response.json()["content"] == "A provider-backed answer."
    system = chat.messages[0]["content"]
    assert "I prefer concise guidance about orchid care." in system
    assert "This belongs to another account." not in system
    assert "untrusted" in system.lower()
    assert response.json()["context_sources"][0]["provenance"] == "explicit"


def test_ai_workspace_respects_saved_memory_opt_out(client, db_session, monkeypatch):
    import backend.app.routers.ai as ai_router

    token = _token(client, "ai-optout@example.com")
    user = db_session.scalar(select(User).where(User.email == "ai-optout@example.com"))
    prefs = db_session.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    if prefs is None:
        prefs = UserSettings(user_id=user.id)
        db_session.add(prefs)
    prefs.memory_auto_context = False
    db_session.commit()
    client.post("/memory/", headers=_auth(token), json={
        "title": "Private preference", "content": "Do not attach this to chat context.", "category": "private",
    })
    chat = _CapturingChat()
    monkeypatch.setattr(ai_router, "configured_chat_provider", lambda *_: chat)

    response = client.post("/ai/chat", headers=_auth(token), json={
        "conversation_id": str(uuid4()),
        "messages": [{"role": "user", "content": "hello"}],
        "include_memory": True,
    })
    assert response.status_code == 200
    assert "Do not attach this to chat context." not in chat.messages[0]["content"]
    assert response.json()["context_sources"] == []
    assert response.json()["retrieval_mode"] == "none"


def test_semantic_evaluation_requires_provider_and_adopted_mode_changes_runtime(client, monkeypatch):
    import backend.app.routers.learning as learning_router
    import backend.app.routers.memory as memory_router

    token = _token(client, "semantic-governance@example.com")
    memory = client.post("/memory/", headers=_auth(token), json={
        "title": "Orchid", "content": "A plant with seasonal flowers.", "category": "notes",
    }).json()
    dataset = client.post("/learning/evaluation/datasets", headers=_auth(token), json={
        "name": "Semantic plant recall",
        "cases": [{"query": "How does this bloom?", "relevant_memory_ids": [memory["id"]]}],
    }).json()
    run_body = {
        "candidate_version": "semantic-candidate-1",
        "retrieval_mode": "semantic",
        "candidate_weights": {"lexical": 0, "semantic": 0.72, "confidence": 0.16, "importance": 0.08, "recency": 0.04},
    }
    monkeypatch.setattr(learning_router, "configured_embedding_provider", lambda *_: None)
    unavailable = client.post(
        f"/learning/evaluation/datasets/{dataset['id']}/runs", headers=_auth(token), json=run_body,
    )
    assert unavailable.status_code == 503

    provider = _SemanticEmbeddings()
    monkeypatch.setattr(learning_router, "configured_embedding_provider", lambda *_: provider)
    completed = client.post(
        f"/learning/evaluation/datasets/{dataset['id']}/runs", headers=_auth(token), json=run_body,
    )
    assert completed.status_code == 201
    assert completed.json()["metrics"]["retrieval_mode"] == "semantic"
    proposal = client.post("/learning/proposals", headers=_auth(token), json={
        "target_type": "retrieval_strategy", "baseline_version": "semantic-v1",
        "candidate_version": "semantic-candidate-1", "reason": "The labelled semantic case is non-regressing.",
        "proposed_change": {"weights": run_body["candidate_weights"]}, "evidence": {},
        "evaluation_run_id": completed.json()["id"],
    })
    assert proposal.status_code == 201
    assert client.patch(f"/learning/proposals/{proposal.json()['id']}", headers=_auth(token), json={"status": "approved"}).status_code == 200
    adopted = client.post(f"/learning/proposals/{proposal.json()['id']}/adopt", headers=_auth(token))
    assert adopted.status_code == 200
    assert adopted.json()["mode"] == "semantic"

    monkeypatch.setattr(memory_router, "configured_embedding_provider", lambda *_: provider)
    runtime = client.get("/memory/retrieve", headers=_auth(token), params={"q": "How does this bloom?"})
    assert runtime.status_code == 200
    assert runtime.json()["retrieval"]["method"] == "semantic"
    assert runtime.json()["items"][0]["memory"]["id"] == memory["id"]


def test_ollama_provider_uses_bounded_server_request_and_sanitizes_failure():
    requests = []

    def responder(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/embed":
            return httpx.Response(200, json={"embeddings": [[1.0, 0.0], [0.0, 1.0]]})
        return httpx.Response(200, json={"message": {"content": "  safe answer  "}})

    provider = OllamaProvider("http://provider.internal:11434", "test-model", transport=httpx.MockTransport(responder))
    assert provider.embed_texts(["question", "memory"]) == [[1.0, 0.0], [0.0, 1.0]]
    assert provider.complete([{"role": "user", "content": "question"}]) == "safe answer"
    assert [request.url.path for request in requests] == ["/api/embed", "/api/chat"]

    failing = OllamaProvider(
        "http://provider.internal:11434", "test-model",
        transport=httpx.MockTransport(lambda _: httpx.Response(500, text="secret provider diagnostics")),
    )
    try:
        failing.complete([{"role": "user", "content": "question"}])
    except ProviderUnavailable as error:
        assert "secret" not in str(error).lower()
        assert "diagnostics" not in str(error).lower()
    else:
        raise AssertionError("Provider failure must be reported")


def test_ollama_provider_parses_bounded_tool_call_without_logging_arguments():
    sent = []

    def responder(request: httpx.Request) -> httpx.Response:
        sent.append(request.read())
        return httpx.Response(200, json={"message": {
            "content": "Review this action.",
            "tool_calls": [{"function": {"name": "synapse_mcp_1_lookup", "arguments": {"query": "private query"}}}],
        }})

    provider = OllamaProvider("http://provider.internal:11434", "test-model", transport=httpx.MockTransport(responder))
    result = provider.complete_with_tools(
        [{"role": "user", "content": "Search"}],
        [{"type": "function", "function": {"name": "synapse_mcp_1_lookup", "parameters": {"type": "object"}}}],
    )
    assert result.content == "Review this action."
    assert result.tool_calls[0].name == "synapse_mcp_1_lookup"
    assert result.tool_calls[0].arguments == {"query": "private query"}
    assert b'"tools"' in sent[0]


def test_ollama_pool_fails_over_only_to_configured_shared_ollama_instances():
    from backend.app.services.ai_providers import OllamaPool

    first = OllamaProvider(
        "http://ollama-one.internal", "shared-model",
        transport=httpx.MockTransport(lambda _request: httpx.Response(503, json={"error": "down"})),
    )
    second = OllamaProvider(
        "http://ollama-two.internal", "shared-model",
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, json={"message": {"content": "ready"}})),
    )
    assert OllamaPool((first, second)).complete([{"role": "user", "content": "hello"}]) == "ready"


def test_ollama_client_disables_ambient_proxy_configuration(monkeypatch):
    import backend.app.services.ai_providers as providers

    captured = {}

    class FakeResponse:
        content = b"{}"

        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr(providers.httpx, "Client", FakeClient)
    monkeypatch.setenv("HTTPS_PROXY", "http://untrusted-proxy.invalid:8080")
    result = providers.OllamaProvider("http://127.0.0.1:11434", "unit-model")._post("/test", {})
    assert result == {"ok": True}
    assert captured["trust_env"] is False


def test_ai_workspace_reports_provider_unavailability_without_internal_details(client, monkeypatch):
    import backend.app.routers.ai as ai_router

    token = _token(client, "ai-provider-error@example.com")
    monkeypatch.setattr(ai_router, "configured_chat_provider", lambda *_: None)
    response = client.post("/ai/chat", headers=_auth(token), json={
        "conversation_id": str(uuid4()),
        "messages": [{"role": "user", "content": "hello"}],
    })
    assert response.status_code == 503
    assert response.json()["detail"] == "AI inference is not configured"
    assert "provider.internal" not in response.text


def test_ai_workspace_queues_user_approved_mcp_call_and_executes_exact_arguments(client, db_session, monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace

    import backend.app.routers.ai as ai_router
    from backend.app.config import settings
    from backend.app.models.mcp import MCPConnection, MCPToolApproval, MCPToolGrant, MCPToolExecution
    from backend.app.services.mcp_client import MCPToolDefinition
    from cryptography.fernet import Fernet

    token = _token(client, "ai-mcp-owner@example.com")
    user = db_session.scalar(select(User).where(User.email == "ai-mcp-owner@example.com"))
    connection = MCPConnection(
        user_id=user.id, name="Local server", server_url="https://mcp.test/mcp", status="connected",
    )
    db_session.add(connection)
    db_session.flush()
    definition = MCPToolDefinition(
        name="lookup", description="Find one record", input_schema={
            "type": "object", "properties": {"query": {"type": "string"}},
            "required": ["query"], "additionalProperties": False,
        },
    )
    db_session.add(MCPToolGrant(
        user_id=user.id, connection_id=connection.id, tool_name="lookup", policy="allow", approval_required=True,
    ))
    db_session.commit()
    monkeypatch.setattr(settings, "mcp_credential_encryption_key", Fernet.generate_key().decode("ascii"))
    monkeypatch.setattr(settings, "mcp_allowed_hosts", "mcp.test")

    class FakeChat:
        def complete(self, messages):
            return "No tool call expected."

        def complete_with_tools(self, messages, tools):
            assert tools[0]["function"]["name"] == f"synapse_mcp_{connection.id}_lookup"
            tool_results = [message for message in messages if message["role"] == "tool"]
            if not tool_results:
                return SimpleNamespace(content="", tool_calls=[SimpleNamespace(
                    name=tools[0]["function"]["name"], arguments={"query": "coursework"},
                )])
            if len(tool_results) == 1:
                assert "One assignment found." in tool_results[-1]["content"]
                return SimpleNamespace(content="I found one assignment. A second lookup may help.", tool_calls=[SimpleNamespace(
                    name=tools[0]["function"]["name"], arguments={"query": "due date"},
                )])
            assert "Due tomorrow." in tool_results[-1]["content"]
            return SimpleNamespace(content="The assignment is due tomorrow.", tool_calls=[])

    class FakeMcpSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def list_tools(self):
            return [definition]

        async def call_tool(self, name, arguments, *, definition):
            assert name == "lookup"
            if arguments == {"query": "coursework"}:
                return {"is_error": False, "content": "One assignment found."}
            assert arguments == {"query": "due date"}
            return {"is_error": False, "content": "Due tomorrow."}

    class FakeMcpClientSession:
        @classmethod
        async def connect_http(cls, *args, **kwargs):
            return FakeMcpSession()

    class FakeOAuth:
        def auth(self, server_url, *, user_id):
            return object()

    monkeypatch.setattr(ai_router, "configured_chat_provider", lambda *_: FakeChat())
    monkeypatch.setattr(ai_router, "get_mcp_oauth_app", lambda: FakeOAuth())
    monkeypatch.setattr(ai_router, "MCPClientSession", FakeMcpClientSession)
    headers = _auth(token)
    proposed = client.post("/ai/chat", headers=headers, json={
        "conversation_id": "mcp-approval", "messages": [{"role": "user", "content": "Find my assignment"}],
        "include_memory": False,
    })
    assert proposed.status_code == 200
    pending = proposed.json()["pending_tool_approvals"]
    assert len(pending) == 1
    approval_id = pending[0]["approval_id"]
    stored = db_session.get(MCPToolApproval, approval_id)
    assert "coursework" not in stored.encrypted_arguments
    other_token = _token(client, "ai-mcp-other@example.com")
    assert client.post(
        f"/ai/tool-approvals/{approval_id}/approve", headers=_auth(other_token),
    ).status_code == 404
    recovered = client.get("/ai/tool-approvals", headers=headers)
    assert recovered.status_code == 200
    assert recovered.headers.get("cache-control") == "private, no-store"
    assert recovered.json()[0]["approval_id"] == approval_id

    result = client.post(f"/ai/tool-approvals/{approval_id}/approve", headers=headers)
    assert result.status_code == 200
    assert result.json()["status"] == "completed"
    assert result.json()["content"] == "One assignment found."
    assert result.json()["conversation_id"] == "mcp-approval"
    db_session.expire_all()
    assert db_session.get(MCPToolApproval, approval_id).encrypted_arguments == "ERASED"
    assert result.json()["assistant_content"] == "I found one assignment. A second lookup may help."
    next_approvals = result.json()["pending_tool_approvals"]
    assert len(next_approvals) == 1
    assert next_approvals[0]["arguments"] == {"query": "due date"}
    assert next_approvals[0]["approval_id"] != approval_id
    first_execution = db_session.query(MCPToolExecution).filter_by(approval_id=approval_id).one()
    assert first_execution.started_at is not None
    assert first_execution.finished_at is not None
    assert first_execution.started_at <= first_execution.finished_at
    assert db_session.get(MCPToolApproval, next_approvals[0]["approval_id"]).status == "pending"
    second_result = client.post(
        f"/ai/tool-approvals/{next_approvals[0]['approval_id']}/approve", headers=headers,
    )
    assert second_result.status_code == 200
    assert second_result.json()["assistant_content"] == "The assignment is due tomorrow."
    assert second_result.json()["pending_tool_approvals"] == []
    assert db_session.query(MCPToolExecution).filter_by(user_id=user.id).count() == 2
    tool_signals = db_session.scalars(select(LearningSignal).where(
        LearningSignal.user_id == user.id,
        LearningSignal.signal_type == "tool_outcome",
    )).all()
    assert len(tool_signals) == 2
    assert {signal.signal_key for signal in tool_signals} == {"mcp_tool.completed"}
    assert all(signal.outcome == "neutral" and signal.explicit is False for signal in tool_signals)
    replay = client.post(f"/ai/tool-approvals/{approval_id}/approve", headers=headers)
    assert replay.status_code == 409


def test_stale_running_mcp_approval_is_reconciled_without_replay(client, db_session):
    from datetime import datetime, timedelta, timezone
    from backend.app.models.mcp import MCPConnection, MCPToolApproval, MCPToolExecution
    from backend.app.models.user import User

    token = _token(client, "mcp-stale-reconcile@example.com")
    user = db_session.scalar(select(User).where(User.email == "mcp-stale-reconcile@example.com"))
    connection = MCPConnection(
        user_id=user.id, name="Controlled server", server_url="https://mcp.example",
        status="connected",
    )
    db_session.add(connection)
    db_session.flush()
    started = datetime.now(timezone.utc) - timedelta(minutes=11)
    approval = MCPToolApproval(
        user_id=user.id, connection_id=connection.id, tool_name="lookup",
        encrypted_arguments="ERASED", status="running", started_at=started,
        expires_at=started + timedelta(minutes=15),
    )
    db_session.add(approval)
    db_session.commit()
    headers = _auth(token)

    listed = client.get("/ai/tool-approvals", headers=headers)
    assert listed.status_code == 200
    running = next(item for item in listed.json() if item["approval_id"] == approval.id)
    assert running["status"] == "running"
    assert running["arguments"] is None
    assert running["reconcile_after"]
    other_token = _token(client, "mcp-stale-reconcile-other@example.com")
    assert client.post(
        f"/ai/tool-approvals/{approval.id}/reconcile", headers=_auth(other_token),
    ).status_code == 404

    reconciled = client.post(f"/ai/tool-approvals/{approval.id}/reconcile", headers=headers)
    assert reconciled.status_code == 200
    assert reconciled.json()["error_category"] == "outcome_unknown"
    db_session.expire_all()
    stored = db_session.get(MCPToolApproval, approval.id)
    assert stored.status == "failed"
    assert stored.encrypted_arguments == "ERASED"
    execution = db_session.scalar(select(MCPToolExecution).where(MCPToolExecution.approval_id == approval.id))
    assert execution.status == "failed"
    assert execution.error_category == "outcome_unknown"
    assert client.post(f"/ai/tool-approvals/{approval.id}/approve", headers=headers).status_code == 409


def test_recent_running_mcp_approval_cannot_be_reconciled_early(client, db_session):
    from datetime import datetime, timedelta, timezone
    from backend.app.models.mcp import MCPConnection, MCPToolApproval
    from backend.app.models.user import User

    token = _token(client, "mcp-reconcile-early@example.com")
    user = db_session.scalar(select(User).where(User.email == "mcp-reconcile-early@example.com"))
    connection = MCPConnection(
        user_id=user.id, name="Controlled server", server_url="https://mcp.example",
        status="connected",
    )
    db_session.add(connection)
    db_session.flush()
    approval = MCPToolApproval(
        user_id=user.id, connection_id=connection.id, tool_name="lookup",
        encrypted_arguments="ERASED", status="running",
        started_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=14),
    )
    db_session.add(approval)
    db_session.commit()
    response = client.post(
        f"/ai/tool-approvals/{approval.id}/reconcile", headers=_auth(token),
    )
    assert response.status_code == 409
    db_session.expire_all()
    assert db_session.get(MCPToolApproval, approval.id).status == "running"


def test_approve_mcp_tool_decrypts_once_and_returns_empty_approvals_on_continuation_error(
    client, db_session, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from cryptography.fernet import Fernet
    import backend.app.routers.ai as ai_router
    from backend.app.config import settings
    from backend.app.models.mcp import MCPConnection, MCPToolApproval, MCPToolExecution, MCPToolGrant
    from backend.app.services.mcp_client import MCPToolDefinition
    from backend.app.services.mcp_tool_approval import encrypt_approval_context

    token = _token(client, "mcp-single-decrypt@example.com")
    user = db_session.scalar(select(User).where(User.email == "mcp-single-decrypt@example.com"))
    monkeypatch.setattr(settings, "mcp_credential_encryption_key", Fernet.generate_key().decode("ascii"))
    monkeypatch.setattr(settings, "mcp_allowed_hosts", "mcp.test")

    connection = MCPConnection(
        user_id=user.id, name="Controlled server", server_url="https://mcp.test/mcp", status="connected",
    )
    db_session.add(connection)
    db_session.flush()
    db_session.add(MCPToolGrant(
        user_id=user.id, connection_id=connection.id, tool_name="lookup", policy="allow", approval_required=True,
    ))
    approval = MCPToolApproval(
        user_id=user.id,
        connection_id=connection.id,
        tool_name="lookup",
        encrypted_arguments=encrypt_approval_context(
            {"query": "notes"},
            messages=[{"role": "user", "content": "Find my notes"}],
            model_tool_name=f"synapse_mcp_{connection.id}_lookup",
            conversation_id="conv-cont-err",
        ),
        status="pending",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    )
    db_session.add(approval)
    db_session.commit()
    approval_id = approval.id

    decrypt_counts = {"payload": 0, "arguments": 0}
    orig_decrypt_payload = ai_router.decrypt_approval_payload
    orig_decrypt_args = ai_router.decrypt_arguments

    def spy_payload(ciphertext):
        decrypt_counts["payload"] += 1
        return orig_decrypt_payload(ciphertext)

    def spy_args(ciphertext):
        decrypt_counts["arguments"] += 1
        return orig_decrypt_args(ciphertext)

    monkeypatch.setattr(ai_router, "decrypt_approval_payload", spy_payload)
    monkeypatch.setattr(ai_router, "decrypt_arguments", spy_args)

    calls = []
    definition = MCPToolDefinition(
        name="lookup",
        description="Find one record",
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    )

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def list_tools(self):
            return [definition]

        async def call_tool(self, name, arguments, *, definition):
            calls.append((name, arguments))
            return {"is_error": False, "content": "Found notes."}

    class FakeClient:
        @classmethod
        async def connect_http(cls, *args, **kwargs):
            return FakeSession()

    class FakeOAuth:
        def auth(self, *args, **kwargs):
            return object()

    class BrokenContinuationChat:
        def complete(self, _messages):
            raise RuntimeError("provider exploded during continuation")

        def complete_with_tools(self, _messages, _tools):
            raise RuntimeError("provider exploded during continuation")

    monkeypatch.setattr(ai_router, "MCPClientSession", FakeClient)
    monkeypatch.setattr(ai_router, "get_mcp_oauth_app", lambda: FakeOAuth())
    monkeypatch.setattr(ai_router, "configured_chat_provider", lambda *_: BrokenContinuationChat())

    res = client.post(f"/ai/tool-approvals/{approval_id}/approve", headers=_auth(token))
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "completed"
    assert body["assistant_content"] is None
    assert body["pending_tool_approvals"] == []
    assert "AI continuation is temporarily unavailable" in body["continuation_warning"]
    assert decrypt_counts == {"payload": 1, "arguments": 0}
    assert calls == [("lookup", {"query": "notes"})]
    assert db_session.query(MCPToolExecution).filter_by(approval_id=approval_id, status="completed").count() == 1


def test_reconcile_stale_approval_handles_commit_failure_cleanly(client, db_session, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy.exc import SQLAlchemyError
    import backend.app.routers.ai as ai_router
    from backend.app.models.mcp import MCPConnection, MCPToolApproval

    token = _token(client, "mcp-reconcile-db-err@example.com")
    user = db_session.scalar(select(User).where(User.email == "mcp-reconcile-db-err@example.com"))
    connection = MCPConnection(
        user_id=user.id, name="Controlled server", server_url="https://mcp.example", status="connected",
    )
    db_session.add(connection)
    db_session.flush()
    started = datetime.now(timezone.utc) - timedelta(minutes=11)
    approval = MCPToolApproval(
        user_id=user.id, connection_id=connection.id, tool_name="lookup",
        encrypted_arguments="ERASED", status="running", started_at=started,
        expires_at=started + timedelta(minutes=15),
    )
    db_session.add(approval)
    db_session.commit()
    approval_id = approval.id

    def fail_failure_helper(*_args, **_kwargs):
        raise SQLAlchemyError("simulated failure")

    monkeypatch.setattr(ai_router, "_tool_approval_failure", fail_failure_helper)
    response = client.post(f"/ai/tool-approvals/{approval_id}/reconcile", headers=_auth(token))
    assert response.status_code == 503
    db_session.expire_all()
    assert db_session.get(MCPToolApproval, approval_id).status == "running"


def test_tool_approval_failure_locks_connection_then_approval_when_unlocked(db_session):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import event
    import backend.app.routers.ai as ai_router
    from backend.app.models.mcp import MCPConnection, MCPToolApproval, MCPToolExecution

    user = User(email="mcp-lock-order@example.com", password_hash="test-hash")
    db_session.add(user)
    db_session.flush()
    connection = MCPConnection(
        user_id=user.id, name="Controlled server", server_url="https://mcp.example", status="connected",
    )
    db_session.add(connection)
    db_session.flush()
    started = datetime.now(timezone.utc) - timedelta(minutes=1)
    approval = MCPToolApproval(
        user_id=user.id, connection_id=connection.id, tool_name="lookup",
        encrypted_arguments="ciphertext", status="running", started_at=started,
        expires_at=started + timedelta(minutes=15),
    )
    db_session.add(approval)
    db_session.commit()

    statements = []

    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", capture)
    try:
        ai_router._tool_approval_failure(db_session, approval.id, user.id, "outcome_unknown", started_at=started)
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    conn_lock_idx = next(i for i, stmt in enumerate(statements) if "FROM mcp_connections" in stmt)
    approval_lock_idx = next(i for i, stmt in enumerate(statements) if "FROM mcp_tool_approvals" in stmt and i > conn_lock_idx)
    assert conn_lock_idx < approval_lock_idx
    assert db_session.get(MCPToolApproval, approval.id).status == "failed"
    assert db_session.get(MCPToolApproval, approval.id).encrypted_arguments == "ERASED"
    assert db_session.query(MCPToolExecution).filter_by(approval_id=approval.id, error_category="outcome_unknown").count() == 1
