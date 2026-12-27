from uuid import uuid4
from types import SimpleNamespace

from backend.app.models import AutomationExecution
from backend.app.routers import workspace_ext


def _create_automation(client, email="enqueue@example.com"):
    assert client.post("/auth/register", json={"email": email, "password": "SecurePassword123"}).status_code == 201
    login = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = client.post(
        "/automations/",
        headers=headers,
        json={"name": "Durable run", "trigger_type": "manual", "action_type": "create_task", "action_label": "Review"},
    )
    assert created.status_code == 201
    return headers, created.json()


def test_enqueue_fails_closed_without_worker_and_creates_no_row(client, db_session, monkeypatch):
    headers, automation = _create_automation(client)
    monkeypatch.setattr(workspace_ext, "lock_ready_worker", lambda *args, **kwargs: None)
    response = client.post(
        f"/automations/{automation['id']}/executions",
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 503
    assert response.json()["error_category"] == "worker_unavailable"
    assert db_session.query(AutomationExecution).count() == 0


def test_enqueue_authentication_error_uses_safe_contract_envelope(client):
    response = client.post(
        f"/automations/1/executions",
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 401
    assert response.json() == {
        "error_category": "authentication_required",
        "detail": "Authentication is required.",
    }


def test_enqueue_and_replay_preserve_snapshot_and_sequence(client, db_session, monkeypatch):
    headers, automation = _create_automation(client, "replay-enqueue@example.com")
    monkeypatch.setattr(
        workspace_ext,
        "lock_ready_worker",
        lambda *args, **kwargs: SimpleNamespace(
            supported_actions=["create_task", "record_activity"]
        ),
    )
    key = str(uuid4())
    accepted = client.post(
        f"/automations/{automation['id']}/executions",
        headers={**headers, "Idempotency-Key": key},
    )
    assert accepted.status_code == 202
    assert accepted.json()["status"] == "queued"
    assert isinstance(accepted.json()["execution_id"], str)
    execution = db_session.get(AutomationExecution, int(accepted.json()["execution_id"]))
    snapshot = dict(execution.action_snapshot)
    sequence = execution.run_sequence

    changed = client.patch(
        f"/automations/{automation['id']}",
        headers=headers,
        json={"action_label": "Changed after acceptance"},
    )
    assert changed.status_code == 200
    monkeypatch.setattr(workspace_ext, "lock_ready_worker", lambda *args, **kwargs: None)
    replay = client.post(
        f"/automations/{automation['id']}/executions",
        headers={**headers, "Idempotency-Key": key},
    )
    assert replay.status_code == 200
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert replay.json()["definition_version"] == 1
    assert execution.action_snapshot == snapshot
    assert execution.run_sequence == sequence
    assert db_session.query(AutomationExecution).count() == 1


def test_enqueue_rejects_missing_invalid_key_and_nonempty_body(client, db_session, monkeypatch):
    headers, automation = _create_automation(client, "bad-key@example.com")
    monkeypatch.setattr(
        workspace_ext,
        "lock_ready_worker",
        lambda *args, **kwargs: SimpleNamespace(
            supported_actions=["create_task", "record_activity"]
        ),
    )
    url = f"/automations/{automation['id']}/executions"
    missing = client.post(url, headers=headers)
    invalid = client.post(url, headers={**headers, "Idempotency-Key": "not-a-uuid"})
    body = client.post(url, headers={**headers, "Idempotency-Key": str(uuid4())}, json={})
    assert missing.status_code == 422
    assert invalid.status_code == 422
    assert body.status_code == 422
    assert db_session.query(AutomationExecution).count() == 0


def test_enqueue_cross_user_automation_is_not_disclosed(client, db_session, monkeypatch):
    owner_headers, automation = _create_automation(client, "enqueue-owner@example.com")
    other_headers, _other_automation = _create_automation(client, "enqueue-other@example.com")
    monkeypatch.setattr(
        workspace_ext,
        "lock_ready_worker",
        lambda *args, **kwargs: SimpleNamespace(
            supported_actions=["create_task", "record_activity"]
        ),
    )
    response = client.post(
        f"/automations/{automation['id']}/executions",
        headers={**other_headers, "Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 404
    assert response.json()["error_category"] == "automation_unavailable"
    assert db_session.query(AutomationExecution).count() == 0
