from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import select

from backend.app.models import Automation, AutomationExecution, AutomationExecutionAttempt, User
from backend.app.routers import workspace_ext
from backend.app.services.automation_history import (
    InvalidExecutionHistoryQuery,
    decode_history_cursor,
    encode_history_cursor,
    normalize_history_filters,
    safe_action_snapshot,
    safe_result_summary,
)


def _account(client, db, email):
    created = client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    assert created.status_code == 201
    login = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    user = db.scalar(select(User).where(User.email == email))
    return user, headers


def _automation(client, db, email):
    user, headers = _account(client, db, email)
    response = client.post(
        "/automations/",
        headers=headers,
        json={"name": "History rule", "trigger_type": "manual", "action_type": "create_task", "action_label": "Private task"},
    )
    assert response.status_code == 201
    return user, headers, response.json()


def _execution(db, user_id, automation_id, sequence, *, status="failed", created_at=None, retry_of=None):
    now = created_at or datetime.now(timezone.utc)
    row = AutomationExecution(
        user_id=user_id, automation_id=automation_id, status=status, trigger_type="manual",
        definition_version=2, run_sequence=sequence, idempotency_key=str(uuid4()),
        triggered_at=now, created_at=now, available_at=now,
        started_at=now, finished_at=now if status in {"failed", "succeeded", "cancelled"} else None,
        attempt_count=1 if status in {"failed", "succeeded"} else 0, max_attempts=3,
        action_snapshot={"action_type": "create_task", "title": "Private task"},
        automation_name_snapshot="Historical rule", retry_of_execution_id=retry_of,
        error_category="execution_failed" if status == "failed" else None,
    )
    db.add(row)
    db.flush()
    automation = db.get(Automation, automation_id)
    if automation is not None:
        automation.run_sequence = max(automation.run_sequence, sequence)
    if status == "failed":
        db.add(AutomationExecutionAttempt(
            execution_id=row.id, attempt_number=1, worker_id="private-worker", started_at=now,
            finished_at=now, status="failed", error_category="execution_failed",
            error_summary="raw secret must not be forwarded",
            result_summary={"action_type": "create_task", "outcome": "created", "task_id": "17"},
        ))
    db.flush()
    return row


def test_history_uses_stable_keyset_order_and_filter_bound_cursor(client, db_session):
    user, headers, automation = _automation(client, db_session, "history-page@example.com")
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = [_execution(db_session, user.id, automation["id"], i, created_at=timestamp) for i in (1, 2, 3)]
    db_session.commit()

    first = client.get("/automations/executions?limit=1", headers=headers)
    assert first.status_code == 200
    assert first.json()["items"][0]["execution_id"] == str(rows[2].id)
    cursor = first.json()["next_cursor"]
    second = client.get(f"/automations/executions?limit=1&cursor={cursor}", headers=headers)
    assert second.status_code == 200
    assert second.json()["items"][0]["execution_id"] == str(rows[1].id)
    wrong_filter = client.get(f"/automations/executions?status=queued&cursor={cursor}", headers=headers)
    assert wrong_filter.status_code == 422


def test_history_filters_use_half_open_utc_interval_and_reject_invalid_ranges(client, db_session):
    user, headers, automation = _automation(client, db_session, "history-range@example.com")
    start = datetime(2026, 2, 1, tzinfo=timezone.utc)
    _execution(db_session, user.id, automation["id"], 1, created_at=start)
    _execution(db_session, user.id, automation["id"], 2, created_at=start + timedelta(days=1))
    db_session.commit()
    response = client.get(
        "/automations/executions?created_from=2026-02-01T00:00:00Z&created_before=2026-02-02T00:00:00Z",
        headers=headers,
    )
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert client.get(
        "/automations/executions?created_from=2026-02-02T00:00:00Z&created_before=2026-02-01T00:00:00Z",
        headers=headers,
    ).status_code == 422


def test_cross_user_history_detail_and_attempts_are_not_disclosed(client, db_session):
    owner, _owner_headers, automation = _automation(client, db_session, "history-owner@example.com")
    _other, other_headers, _ = _automation(client, db_session, "history-other@example.com")
    execution = _execution(db_session, owner.id, automation["id"], 1)
    db_session.commit()
    assert client.get("/automations/executions", headers=other_headers).json()["items"] == []
    detail = client.get(f"/automations/{automation['id']}/executions/{execution.id}", headers=other_headers)
    attempts = client.get(f"/automations/{automation['id']}/executions/{execution.id}/attempts", headers=other_headers)
    cancel = client.post(f"/automations/{automation['id']}/executions/{execution.id}/cancel", headers=other_headers)
    retry = client.post(
        f"/automations/{automation['id']}/executions/{execution.id}/retry",
        headers={**other_headers, "Idempotency-Key": str(uuid4())},
    )
    assert detail.status_code == attempts.status_code == 404
    assert detail.json() == attempts.json()
    assert cancel.status_code == retry.status_code == 404


def test_detail_and_attempts_expose_only_safe_allowlisted_summaries(client, db_session):
    user, headers, automation = _automation(client, db_session, "history-safe@example.com")
    execution = _execution(db_session, user.id, automation["id"], 1)
    db_session.commit()
    detail = client.get(f"/automations/{automation['id']}/executions/{execution.id}", headers=headers)
    attempts = client.get(f"/automations/{automation['id']}/executions/{execution.id}/attempts", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["execution_id"] == str(execution.id)
    assert detail.json()["automation_name_snapshot"] == "Historical rule"
    assert detail.json()["result_summary"] == {
        "action_type": "create_task", "outcome": "created", "task_id": "17"
    }
    assert "raw secret" not in detail.text
    assert attempts.status_code == 200
    assert attempts.json()[0]["attempt_id"] == str(execution.attempts[0].id)
    assert "worker_id" not in attempts.text and "lease" not in attempts.text
    assert "raw secret" not in attempts.text


def test_cancel_only_transitions_queued_or_retrying_and_is_user_scoped(client, db_session):
    user, headers, automation = _automation(client, db_session, "history-cancel@example.com")
    queued = _execution(db_session, user.id, automation["id"], 1, status="queued")
    retrying = _execution(db_session, user.id, automation["id"], 2, status="retrying")
    retrying.attempt_count = 1
    db_session.add(AutomationExecutionAttempt(
        execution_id=retrying.id, attempt_number=1, started_at=datetime.now(timezone.utc),
        finished_at=datetime.now(timezone.utc), status="retrying",
    ))
    failed = _execution(db_session, user.id, automation["id"], 3, status="failed")
    db_session.commit()
    cancelled = client.post(f"/automations/{automation['id']}/executions/{queued.id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["error_category"] == "cancelled"
    retrying_cancel = client.post(
        f"/automations/{automation['id']}/executions/{retrying.id}/cancel", headers=headers
    )
    assert retrying_cancel.status_code == 200
    assert retrying_cancel.json()["status"] == "cancelled"
    assert client.post(f"/automations/{automation['id']}/executions/{failed.id}/cancel", headers=headers).status_code == 409


def test_retry_preserves_snapshot_name_replays_same_key_and_enforces_linear_chain(client, db_session, monkeypatch):
    user, headers, automation = _automation(client, db_session, "history-retry@example.com")
    source = _execution(db_session, user.id, automation["id"], 1, status="failed")
    db_session.commit()
    db_session.scalar(select(Automation).where(Automation.id == automation["id"])).name = "New current name"
    db_session.commit()
    ready = SimpleNamespace(supported_actions=["create_task", "record_activity"])
    monkeypatch.setattr(workspace_ext, "lock_ready_worker", lambda *args, **kwargs: ready)
    key = str(uuid4())
    path = f"/automations/{automation['id']}/executions/{source.id}/retry"
    first = client.post(path, headers={**headers, "Idempotency-Key": key})
    assert first.status_code == 202
    child = db_session.get(AutomationExecution, int(first.json()["execution_id"]))
    assert child.retry_of_execution_id == source.id
    assert child.action_snapshot == source.action_snapshot
    assert child.definition_version == source.definition_version
    assert child.automation_name_snapshot == "Historical rule"

    monkeypatch.setattr(workspace_ext, "lock_ready_worker", lambda *args, **kwargs: None)
    replay = client.post(path, headers={**headers, "Idempotency-Key": key})
    assert replay.status_code == 200
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert replay.json()["execution_id"] == str(child.id)
    conflict = client.post(path, headers={**headers, "Idempotency-Key": str(uuid4())})
    assert conflict.status_code == 409
    assert db_session.scalar(select(AutomationExecution).where(
        AutomationExecution.retry_of_execution_id == source.id
    )).id == child.id


def test_retry_requires_compatible_ready_worker_and_failed_source(client, db_session, monkeypatch):
    user, headers, automation = _automation(client, db_session, "history-retry-policy@example.com")
    queued = _execution(db_session, user.id, automation["id"], 1, status="queued")
    db_session.commit()
    path = f"/automations/{automation['id']}/executions/{queued.id}/retry"
    response = client.post(path, headers={**headers, "Idempotency-Key": str(uuid4())})
    assert response.status_code == 409

    failed = _execution(db_session, user.id, automation["id"], 2, status="failed")
    db_session.commit()
    monkeypatch.setattr(workspace_ext, "lock_ready_worker", lambda *args, **kwargs: None)
    unavailable = client.post(
        f"/automations/{automation['id']}/executions/{failed.id}/retry",
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert unavailable.status_code == 503


def test_history_cursor_detects_tampering_and_invalid_range():
    timestamp = datetime.now(timezone.utc)
    statuses, start, before = normalize_history_filters(
        automation_id=4, statuses=["failed", "queued"], created_from=None, created_before=None
    )
    cursor = encode_history_cursor(timestamp, 99, automation_id=4, statuses=statuses, start=start, before=before)
    assert decode_history_cursor(cursor, automation_id=4, statuses=statuses, start=start, before=before)[1] == 99
    with __import__("pytest").raises(InvalidExecutionHistoryQuery):
        decode_history_cursor(cursor + "A", automation_id=4, statuses=statuses, start=start, before=before)
    with __import__("pytest").raises(InvalidExecutionHistoryQuery):
        normalize_history_filters(
            automation_id=None, statuses=["unknown"], created_from=None, created_before=None
        )


def test_action_and_result_projection_rejects_unexpected_payload_keys():
    assert safe_action_snapshot({"action_type": "create_task", "title": "Review", "secret": "x"}) is None
    assert safe_result_summary(
        {"action_type": "create_task", "title": "Review"},
        {"action_type": "create_task", "outcome": "created", "task_id": "10", "secret": "x"},
    ) is None
