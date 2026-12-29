from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.app.models import ActivityEvent, Automation, AutomationExecution, Task
from backend.app.routers import workspace_ext
from backend.app.services.automation_actions import (
    ACTION_REGISTRY,
    AutomationActionError,
    build_action_snapshot,
    execute_action_snapshot,
    validate_action_snapshot,
)
from backend.app.services.automation_execution import (
    ExecutionErrorCategory,
    ExecutionServiceError,
    create_automation_execution,
    safe_error_payload,
)
from backend.app.models.user import User


@pytest.mark.parametrize(
    ("action_type", "expected_snapshot"),
    [
        ("create_task", {"action_type": "create_task", "title": "Review item"}),
        ("record_activity", {"action_type": "record_activity", "automation_name": "Registry rule"}),
    ],
)
def test_registered_actions_build_and_validate_snapshots(action_type, expected_snapshot):
    automation = SimpleNamespace(
        action_type=action_type,
        name="Registry rule",
        action_label="Review item" if action_type == "create_task" else None,
    )

    snapshot = build_action_snapshot(automation)
    definition, config = validate_action_snapshot(snapshot)

    assert action_type in ACTION_REGISTRY
    assert snapshot == expected_snapshot
    assert isinstance(config, definition.config_model)


def test_unknown_action_is_rejected():
    with pytest.raises(AutomationActionError):
        build_action_snapshot(SimpleNamespace(action_type="run_shell", name="Bad", action_label=None))


def test_notify_planned_is_not_a_durable_action(db_session):
    user = User(email="notify-registry@example.com", password_hash="test-hash")
    db_session.add(user)
    db_session.flush()
    automation = Automation(
        user_id=user.id,
        name="Notify rule",
        trigger_type="manual",
        action_type="notify_planned",
    )
    db_session.add(automation)
    db_session.flush()

    with pytest.raises(ExecutionServiceError) as raised:
        create_automation_execution(
            db_session,
            user_id=user.id,
            automation_id=automation.id,
            idempotency_key="notify-request",
        )

    assert raised.value.category == ExecutionErrorCategory.UNSUPPORTED_ACTION
    assert db_session.scalar(select(AutomationExecution)) is None


@pytest.mark.parametrize(
    "snapshot",
    [
        {"action_type": "create_task"},
        {"action_type": "create_task", "title": "x" * 141},
        {"action_type": "record_activity", "automation_name": "valid", "secret": "ignored?"},
        {"action_type": "notify_planned"},
    ],
)
def test_invalid_or_unavailable_action_snapshots_are_rejected(snapshot):
    with pytest.raises(AutomationActionError):
        validate_action_snapshot(snapshot)


def test_task_action_stages_task_and_activity_in_callers_transaction(db_session):
    user = User(email="task-registry@example.com", password_hash="test-hash")
    db_session.add(user)
    db_session.flush()
    automation = Automation(
        user_id=user.id,
        name="Task rule",
        trigger_type="manual",
        action_type="create_task",
        action_label="Review this",
    )
    db_session.add(automation)
    db_session.flush()

    result = execute_action_snapshot(
        db_session,
        user_id=user.id,
        automation_id=automation.id,
        snapshot=build_action_snapshot(automation),
    )
    db_session.flush()

    task = db_session.scalar(select(Task).where(Task.user_id == user.id))
    event = db_session.scalar(select(ActivityEvent).where(ActivityEvent.user_id == user.id))
    assert task is not None and task.title == "Review this"
    assert event is not None and event.entity_id == task.id
    assert result == {"action_type": "create_task", "outcome": "created", "task_id": str(task.id)}
    assert event.module == "tasks" and event.action == "created"
    assert db_session.in_transaction()


def test_activity_action_stages_activity_in_callers_transaction(db_session):
    user = User(email="activity-registry@example.com", password_hash="test-hash")
    db_session.add(user)
    db_session.flush()
    automation = Automation(
        user_id=user.id,
        name="Activity rule",
        trigger_type="manual",
        action_type="record_activity",
    )
    db_session.add(automation)
    db_session.flush()

    result = execute_action_snapshot(
        db_session,
        user_id=user.id,
        automation_id=automation.id,
        snapshot=build_action_snapshot(automation),
    )
    db_session.flush()

    event = db_session.scalar(select(ActivityEvent).where(ActivityEvent.user_id == user.id))
    assert event is not None
    assert event.module == "automations" and event.action == "completed"
    assert event.entity_id == automation.id
    assert result == {"action_type": "record_activity", "outcome": "recorded", "activity_id": str(event.id)}
    assert "Activity rule" in event.summary
    assert db_session.query(Task).filter(Task.user_id == user.id).count() == 0


def _create_authenticated_automation(client, *, action_type: str, email: str):
    registered = client.post(
        "/auth/register", json={"email": email, "password": "SecurePassword123"}
    )
    assert registered.status_code == 201
    login = client.post(
        "/auth/login", data={"username": email, "password": "SecurePassword123"}
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = client.post(
        "/automations/",
        headers=headers,
        json={"name": "Route rule", "trigger_type": "manual", "action_type": action_type},
    )
    assert response.status_code == 201
    return headers, response.json()


def test_synchronous_route_records_activity_and_preserves_response(client, db_session):
    headers, automation = _create_authenticated_automation(
        client, action_type="record_activity", email="sync-activity@example.com"
    )
    rule = db_session.get(Automation, automation["id"])
    user_id = rule.user_id
    initial_count = db_session.query(ActivityEvent).filter(ActivityEvent.user_id == user_id).count()

    response = client.post(f"/automations/{automation['id']}/run", headers=headers)

    assert response.status_code == 200
    assert response.json()["last_status"] == "completed"
    assert response.json()["last_run_at"] is not None
    assert response.json()["id"] == automation["id"]
    assert rule.run_sequence == 1
    assert db_session.query(ActivityEvent).filter(ActivityEvent.user_id == user_id).count() == initial_count + 1
    assert db_session.query(Task).filter(Task.user_id == user_id).count() == 0


def test_each_synchronous_run_advances_shared_sequence(client, db_session):
    headers, automation = _create_authenticated_automation(
        client, action_type="record_activity", email="sync-sequence@example.com"
    )
    first = client.post(f"/automations/{automation['id']}/run", headers=headers)
    second = client.post(f"/automations/{automation['id']}/run", headers=headers)
    assert first.status_code == second.status_code == 200
    assert db_session.get(Automation, automation["id"]).run_sequence == 2


def test_planned_notification_keeps_legacy_skip_but_is_not_executable(client, db_session):
    headers, automation = _create_authenticated_automation(
        client, action_type="notify_planned", email="sync-notify@example.com"
    )

    response = client.post(f"/automations/{automation['id']}/run", headers=headers)

    assert response.status_code == 200
    assert response.json()["last_status"] == "skipped_not_connected"
    assert response.json()["last_run_at"] is not None
    assert db_session.query(Task).count() == 0


def test_injected_action_failure_rolls_back_and_returns_safe_error(client, db_session, monkeypatch):
    headers, automation_data = _create_authenticated_automation(
        client, action_type="create_task", email="failure-rollback@example.com"
    )
    automation = db_session.get(Automation, automation_data["id"])
    user_id = automation.user_id
    activity_before = db_session.query(ActivityEvent).filter(ActivityEvent.user_id == user_id).count()
    task_before = db_session.query(Task).filter(Task.user_id == user_id).count()

    def stage_then_fail(db, *, user_id, automation_id, snapshot):
        task = Task(user_id=user_id, title="partially staged", status="todo", priority="medium")
        db.add(task)
        db.flush()
        from backend.app.services.activity import record_activity

        record_activity(
            db,
            user_id=user_id,
            module="tasks",
            action="created",
            entity_type="task",
            entity_id=task.id,
            summary="partially staged",
        )
        raise RuntimeError("password=raw-internal-detail")

    monkeypatch.setattr(workspace_ext, "execute_action_snapshot", stage_then_fail)
    response = client.post(f"/automations/{automation.id}/run", headers=headers)

    assert response.status_code == 500
    assert "raw-internal-detail" not in response.text
    assert response.json()["detail"] == "Could not run automation"
    db_session.expire_all()
    refreshed = db_session.get(Automation, automation.id)
    assert refreshed.last_run_at is None
    assert refreshed.last_status == "configured_not_scheduled"
    assert db_session.query(Task).filter(Task.user_id == user_id).count() == task_before
    assert db_session.query(ActivityEvent).filter(ActivityEvent.user_id == user_id).count() == activity_before


def test_safe_serialized_action_errors_never_include_detail():
    detail = "internal SQL token=secret"
    payload = safe_error_payload(ExecutionErrorCategory.UNSUPPORTED_ACTION, detail)

    assert detail not in str(payload)
    assert payload["error_category"] == "unsupported_action"
