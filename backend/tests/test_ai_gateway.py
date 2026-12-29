import pytest
from fastapi import HTTPException
from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from backend.app.models.ai_gateway import AiApiKey, AiApiKeyEvent, AiEntitlementEvent, AiRateLimitEvent, AiUsageEvent, AiUserEntitlement
from backend.app.models.user import User
from backend.app.services.ai_gateway import authenticate_api_key, metered_embedding_provider, reserve_ai_request


def _token(client, email: str) -> str:
    client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    response = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    assert response.status_code == 200
    return response.json()["access_token"]


def _new_account(client, email: str) -> tuple[str, str]:
    created = client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    assert created.status_code == 201
    login = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    assert login.status_code == 200
    return login.json()["access_token"], created.json()["initial_api_key"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class _Chat:
    def complete(self, _messages):
        return "A measured answer."


def test_api_key_is_user_scoped_hash_only_and_shown_once(client, db_session):
    owner, key = _new_account(client, "gateway-owner@example.com")
    other, other_key = _new_account(client, "gateway-other@example.com")
    assert key.startswith("syn_live_")
    metadata = client.get("/ai/api-key", headers=_auth(owner)).json()
    assert metadata["active"] is True
    assert metadata["key_prefix"] == key[:16]
    assert "api_key" not in metadata
    metadata_response = client.get("/ai/api-key", headers=_auth(owner))
    assert metadata_response.headers["cache-control"] == "private, no-store"
    other_metadata = client.get("/ai/api-key", headers=_auth(other)).json()
    assert other_metadata["active"] is True
    assert other_metadata["key_prefix"] == other_key[:16]
    assert other_metadata["key_prefix"] != metadata["key_prefix"]
    owner_id = db_session.scalar(select(User.id).where(User.email == "gateway-owner@example.com"))
    stored = db_session.scalar(select(AiApiKey).where(AiApiKey.user_id == owner_id))
    assert stored is not None
    assert stored.key_hash != key
    assert key not in stored.key_hash
    assert authenticate_api_key(db_session, key) == stored.user_id

    assert client.post("/ai/api-key", headers=_auth(owner)).status_code == 409
    rotated = client.post("/ai/api-key/rotate", headers=_auth(owner))
    assert rotated.status_code == 200
    assert rotated.headers["cache-control"] == "no-store"


def test_new_free_account_receives_unique_key_with_the_registration_response(client):
    first = client.post("/auth/register", json={"email": "gateway-register-one@example.com", "password": "SecurePassword123"})
    second = client.post("/auth/register", json={"email": "gateway-register-two@example.com", "password": "SecurePassword123"})
    assert first.status_code == second.status_code == 201
    first_key = first.json()["initial_api_key"]
    second_key = second.json()["initial_api_key"]
    assert first_key.startswith("syn_live_") and second_key.startswith("syn_live_")
    assert first_key != second_key
    assert first.headers["cache-control"] == "no-store"


def test_client_cannot_assign_or_modify_its_plan(client):
    token, _key = _new_account(client, "self-plan-change@example.com")
    attempt = client.post("/ai/api-key", headers=_auth(token), json={
        "plan": "student",
        "requests_per_minute": 1000000,
    })
    assert attempt.status_code == 409
    assert client.get("/ai/usage", headers=_auth(token)).json()["plan"] == "personal"


def test_ai_plan_catalog_requires_auth_and_reflects_backend_settings(client, monkeypatch):
    import backend.app.routers.ai as ai_router

    assert client.get("/ai/plans").status_code == 401
    token, _key = _new_account(client, "plan-catalog@example.com")
    monkeypatch.setattr(ai_router.settings, "personal_requests_per_minute", 7)
    monkeypatch.setattr(ai_router.settings, "personal_daily_request_limit", 120)
    monkeypatch.setattr(ai_router.settings, "personal_monthly_request_limit", 2400)
    monkeypatch.setattr(ai_router.settings, "personal_concurrent_request_limit", 3)
    monkeypatch.setattr(ai_router.settings, "student_requests_per_minute", 14)
    monkeypatch.setattr(ai_router.settings, "student_daily_request_limit", 300)
    monkeypatch.setattr(ai_router.settings, "student_monthly_request_limit", 6000)
    monkeypatch.setattr(ai_router.settings, "student_concurrent_request_limit", 4)

    response = client.get("/ai/plans", headers=_auth(token))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert body["beta"] is True
    assert body["self_service_upgrades_enabled"] is False
    assert body["future_plans"] == ["Developer/Researcher", "Teams/Enterprise"]
    by_plan = {item["plan"]: item for item in body["plans"]}
    assert set(by_plan.keys()) == {"personal", "student"}
    assert by_plan["personal"] == {
        "plan": "personal",
        "name": "Personal",
        "billing_model": "free",
        "verification_required": False,
        "requests_per_minute_limit": 7,
        "daily_request_limit": 120,
        "monthly_request_limit": 2400,
        "concurrent_request_limit": 3,
    }
    assert by_plan["student"] == {
        "plan": "student",
        "name": "Student",
        "billing_model": "paid_beta_unavailable",
        "verification_required": False,
        "requests_per_minute_limit": 14,
        "daily_request_limit": 300,
        "monthly_request_limit": 6000,
        "concurrent_request_limit": 4,
    }
    serialized = response.text.lower()
    assert "ollama" not in serialized
    assert "secret" not in serialized
    assert "subscription_admin" not in serialized


def test_key_rotation_and_revocation_reject_old_keys(client):
    token, first = _new_account(client, "gateway-lifecycle@example.com")
    rotated = client.post("/ai/api-key/rotate", headers=_auth(token))
    assert rotated.status_code == 200
    second = rotated.json()["api_key"]
    assert second != first
    assert client.post("/ai/v1/chat", headers={"X-Synapse-API-Key": first}, json={
        "conversation_id": "c1", "messages": [{"role": "user", "content": "hello"}], "include_memory": False,
    }).status_code == 401
    assert client.delete("/ai/api-key", headers=_auth(token)).status_code == 204
    assert client.post("/ai/v1/chat", headers={"X-Synapse-API-Key": second}, json={
        "conversation_id": "c2", "messages": [{"role": "user", "content": "hello"}], "include_memory": False,
    }).status_code == 401


def test_developer_key_routes_through_metered_chat_without_forwarding_identity(client, monkeypatch, db_session):
    import backend.app.routers.ai as ai_router

    _token_value, key = _new_account(client, "gateway-inference@example.com")
    monkeypatch.setattr(ai_router, "configured_chat_provider", lambda *_: _Chat())
    response = client.post("/ai/v1/chat", headers={"X-Synapse-API-Key": key}, json={
        "conversation_id": "gateway-call-1",
        "messages": [{"role": "user", "content": "Explain a hash map"}],
        "include_memory": False,
    })
    assert response.status_code == 200
    assert response.json()["content"] == "A measured answer."
    user_id = db_session.scalar(select(User.id).where(User.email == "gateway-inference@example.com"))
    usage = db_session.scalar(select(AiUsageEvent).where(AiUsageEvent.user_id == user_id))
    assert usage is not None and usage.status == "succeeded"
    assert usage.provider == "ollama"
    assert usage.input_tokens_estimated > 0 and usage.output_tokens_estimated > 0
    assert "Explain a hash map" not in repr(usage.__dict__)


def test_provider_failure_is_safe_and_still_metered(client, monkeypatch, db_session):
    import backend.app.routers.ai as ai_router
    from backend.app.services.ai_providers import ProviderUnavailable

    class FailingChat:
        def complete(self, _messages):
            raise ProviderUnavailable("private provider detail must not reach the caller")

    _token_value, key = _new_account(client, "gateway-provider-failure@example.com")
    monkeypatch.setattr(ai_router, "configured_chat_provider", lambda *_: FailingChat())
    response = client.post("/ai/v1/chat", headers={"X-Synapse-API-Key": key}, json={
        "conversation_id": "gateway-failure-1",
        "messages": [{"role": "user", "content": "A private question"}],
        "include_memory": False,
    })
    assert response.status_code == 503
    assert "private provider detail" not in response.text
    user_id = db_session.scalar(select(User.id).where(User.email == "gateway-provider-failure@example.com"))
    usage = db_session.scalar(select(AiUsageEvent).where(AiUsageEvent.user_id == user_id))
    assert usage is not None and usage.status == "failed"
    assert usage.error_category == "http_503"


def test_embedding_calls_used_by_memory_and_learning_share_user_metering(client, db_session):
    _token_value, _key = _new_account(client, "gateway-embedding@example.com")
    user_id = db_session.scalar(select(User.id).where(User.email == "gateway-embedding@example.com"))

    class Embeddings:
        def embed_texts(self, texts):
            assert texts == ["user-owned query"]
            return [[0.25, 0.75]]

    metered = metered_embedding_provider(db_session, user_id, Embeddings(), "shared-embed-model")
    assert metered.embed_texts(["user-owned query"]) == [[0.25, 0.75]]
    event = db_session.scalar(select(AiUsageEvent).where(AiUsageEvent.user_id == user_id))
    assert event is not None and event.model == "shared-embed-model"
    assert event.input_tokens_estimated == 4
    assert event.output_tokens_estimated == 0
    assert "user-owned query" not in repr(event.__dict__)


def test_entitlement_limits_are_server_owned_and_reservations_are_enforced(client, db_session, monkeypatch):
    import backend.app.services.ai_gateway as gateway

    token = _token(client, "gateway-quota@example.com")
    user = db_session.scalar(select(User).where(User.email == "gateway-quota@example.com"))
    assert user is not None
    monkeypatch.setattr(gateway.settings, "personal_concurrent_request_limit", 1)
    reserve_ai_request(db_session, user.id, "00000000-0000-4000-8000-000000000001")
    with pytest.raises(HTTPException) as error:
        reserve_ai_request(db_session, user.id, "00000000-0000-4000-8000-000000000002")
    assert error.value.status_code == 429
    assert "limit" in error.value.detail
    recorded = db_session.scalars(select(AiRateLimitEvent).where(AiRateLimitEvent.user_id == user.id)).all()
    assert len(recorded) == 1
    assert recorded[0].category == "concurrency"
    assert recorded[0].event_count == 1


def test_personal_and_student_plan_limits_are_centrally_enforced(client, db_session, monkeypatch):
    import backend.app.services.ai_gateway as gateway

    operator = _token(client, "subscription-operator@example.com")
    personal_token, personal_user = _new_account(client, "subscription-personal@example.com")
    student_token, student_user = _new_account(client, "subscription-student@example.com")
    operator_id = db_session.scalar(select(User.id).where(User.email == "subscription-operator@example.com"))
    personal_id = db_session.scalar(select(User.id).where(User.email == "subscription-personal@example.com"))
    student_id = db_session.scalar(select(User.id).where(User.email == "subscription-student@example.com"))
    assert operator_id and personal_id and student_id
    monkeypatch.setattr(gateway.settings, "subscription_admin_user_ids", str(operator_id))
    monkeypatch.setattr(gateway.settings, "personal_requests_per_minute", 1)
    monkeypatch.setattr(gateway.settings, "student_requests_per_minute", 2)
    expiry = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    grant = client.post(f"/ai/admin/entitlements/{student_id}/student", headers=_auth(operator), json={
        "expires_at": expiry, "reason": "Initial operator grant",
    })
    assert grant.status_code == 200
    assert grant.json()["plan"] == "student"

    personal_entitlement = db_session.get(AiUserEntitlement, personal_id)
    assert personal_entitlement is not None and personal_entitlement.plan == "personal"
    student_entitlement = db_session.get(AiUserEntitlement, student_id)
    assert student_entitlement is not None and student_entitlement.plan == "student"
    assert client.get("/ai/usage", headers=_auth(personal_token)).json()["requests_per_minute_limit"] == 1
    assert client.get("/ai/usage", headers=_auth(student_token)).json()["requests_per_minute_limit"] == 2
    reserve_ai_request(db_session, personal_id, "10000000-0000-4000-8000-000000000001")
    with pytest.raises(HTTPException) as personal_error:
        reserve_ai_request(db_session, personal_id, "10000000-0000-4000-8000-000000000002")
    assert personal_error.value.status_code == 429
    reserve_ai_request(db_session, student_id, "20000000-0000-4000-8000-000000000001")
    reserve_ai_request(db_session, student_id, "20000000-0000-4000-8000-000000000002")
    with pytest.raises(HTTPException) as student_error:
        reserve_ai_request(db_session, student_id, "20000000-0000-4000-8000-000000000003")
    assert student_error.value.status_code == 429


def test_student_entitlement_operator_lifecycle_expiration_revocation_and_isolation(client, db_session, monkeypatch):
    import backend.app.services.ai_gateway as gateway

    operator = _token(client, "entitlement-admin@example.com")
    target = _token(client, "entitlement-target@example.com")
    other = _token(client, "entitlement-other@example.com")
    operator_id = db_session.scalar(select(User.id).where(User.email == "entitlement-admin@example.com"))
    target_id = db_session.scalar(select(User.id).where(User.email == "entitlement-target@example.com"))
    other_id = db_session.scalar(select(User.id).where(User.email == "entitlement-other@example.com"))
    assert operator_id and target_id and other_id
    path = f"/ai/admin/entitlements/{target_id}/student"
    payload = {"expires_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(), "reason": "Approved access"}

    assert client.post(path, headers=_auth(target), json=payload).status_code == 403
    monkeypatch.setattr(gateway.settings, "subscription_admin_user_ids", str(operator_id))
    assert client.post(f"/ai/admin/entitlements/{operator_id}/student", headers=_auth(operator), json=payload).status_code == 403
    assert client.post(path, headers=_auth(operator), json={**payload, "reason": "   "}).status_code == 422
    assert client.post(path, headers=_auth(operator), json=payload).status_code == 200
    assert client.post(path, headers=_auth(operator), json=payload).status_code == 409
    assert client.post(path, headers=_auth(operator), json={
        "expires_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "reason": "Expired in the past",
    }).status_code == 422
    assert client.post("/ai/admin/entitlements/999999/student", headers=_auth(operator), json=payload).status_code == 404
    assert client.get("/ai/usage", headers=_auth(other)).json()["plan"] == "personal"

    extension = client.post(path + "/extend", headers=_auth(operator), json={
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=10)).isoformat(),
        "reason": "Term extended",
    })
    assert extension.status_code == 200
    revoke = client.post(path + "/revoke", headers=_auth(operator), json={"reason": "Access ended"})
    assert revoke.status_code == 200 and revoke.json()["status"] == "revoked"
    assert client.get("/ai/usage", headers=_auth(target)).json()["plan"] == "personal"

    reactivated = client.post(path, headers=_auth(operator), json=payload)
    assert reactivated.status_code == 200 and reactivated.json()["status"] == "active"
    entitlement = db_session.get(AiUserEntitlement, target_id)
    assert entitlement is not None
    entitlement.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    expired = client.get("/ai/usage", headers=_auth(target))
    assert expired.status_code == 200
    assert expired.json()["plan"] == "personal"
    assert expired.json()["subscription_status"] == "expired"
    actions = db_session.scalars(select(AiEntitlementEvent.action).where(
        AiEntitlementEvent.user_id == target_id,
    ).order_by(AiEntitlementEvent.id)).all()
    assert actions == ["student_granted", "student_extended", "student_revoked", "student_reactivated", "student_expired"]
    events = db_session.scalars(select(AiEntitlementEvent).where(AiEntitlementEvent.user_id == target_id)).all()
    assert all(event.actor_user_id == operator_id for event in events[:-1])
    assert events[-1].actor_user_id is None


@pytest.mark.parametrize("plan", ["personal", "student"])
@pytest.mark.parametrize("category", ["rate", "daily", "monthly", "concurrency"])
def test_each_plan_enforces_every_quota_window(client, db_session, monkeypatch, plan, category):
    from datetime import datetime, timedelta, timezone
    import backend.app.services.ai_gateway as gateway

    token = _token(client, f"quota-{plan}-{category}@example.com")
    user_id = db_session.scalar(select(User.id).where(User.email == f"quota-{plan}-{category}@example.com"))
    assert user_id is not None
    entitlement = db_session.get(AiUserEntitlement, user_id)
    assert entitlement is not None
    if plan == "student":
        entitlement.plan = "student"
        entitlement.expires_at = datetime.now(timezone.utc) + timedelta(days=1)
        db_session.commit()
    prefix = plan
    values = {
        "requests_per_minute": 50,
        "daily_request_limit": 50,
        "monthly_request_limit": 50,
        "concurrent_request_limit": 10,
    }
    values[{"rate": "requests_per_minute", "daily": "daily_request_limit", "monthly": "monthly_request_limit", "concurrency": "concurrent_request_limit"}[category]] = 1
    for name, value in values.items():
        monkeypatch.setattr(gateway.settings, f"{prefix}_{name}", value)

    if category == "concurrency":
        reserve_ai_request(db_session, user_id, f"30000000-0000-4000-8000-{len(category):012d}")
    else:
        db_session.add(AiUsageEvent(
            user_id=user_id,
            request_id=f"quota-seed-{plan}-{category}",
            provider="ollama",
            model="test-model",
            input_tokens_estimated=1,
            output_tokens_estimated=1,
            latency_ms=1,
            status="succeeded",
            created_at=datetime.now(timezone.utc),
        ))
        db_session.commit()
    with pytest.raises(HTTPException) as error:
        reserve_ai_request(db_session, user_id, f"40000000-0000-4000-8000-{len(category):012d}")
    assert error.value.status_code == 429
    rate_event = db_session.scalar(select(AiRateLimitEvent).where(AiRateLimitEvent.user_id == user_id))
    assert rate_event is not None and rate_event.category == category


def test_key_audit_records_do_not_store_secret_material(client, db_session):
    token, initial_key = _new_account(client, "gateway-audit@example.com")
    client.post("/ai/api-key/rotate", headers=_auth(token))
    client.delete("/ai/api-key", headers=_auth(token))
    actions = db_session.scalars(select(AiApiKeyEvent.action).order_by(AiApiKeyEvent.id)).all()
    assert actions == ["created", "rotated", "revoked"]
    assert initial_key not in repr(db_session.scalars(select(AiApiKeyEvent)).all())


def test_non_ascii_api_key_is_rejected(client, db_session):
    with pytest.raises(HTTPException) as error:
        authenticate_api_key(db_session, "syn_live_" + "x" * 32 + "🔒")
    assert error.value.status_code == 401


def test_expired_user_key_is_rejected(client, db_session):
    _token_value, key = _new_account(client, "gateway-expiry@example.com")
    user_id = db_session.scalar(select(User.id).where(User.email == "gateway-expiry@example.com"))
    record = db_session.scalar(select(AiApiKey).where(AiApiKey.user_id == user_id))
    assert record is not None
    from datetime import datetime, timedelta, timezone
    record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    response = client.post("/ai/v1/chat", headers={"X-Synapse-API-Key": key}, json={
        "conversation_id": "gateway-expired-1",
        "messages": [{"role": "user", "content": "hello"}],
        "include_memory": False,
    })
    assert response.status_code == 401
