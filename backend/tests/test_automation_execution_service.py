from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from backend.app.models import Automation, AutomationExecution, User
from backend.app.services.automation_execution import (
    DEFAULT_MAX_ATTEMPTS,
    MAX_AUTOMATION_ATTEMPTS,
    ExecutionErrorCategory,
    ExecutionServiceError,
    InvalidExecutionTransition,
    create_automation_execution,
    safe_error_payload,
    validate_max_attempts,
    validate_transition,
)


def make_user(db, email):
    user = User(email=email, password_hash="test-hash")
    db.add(user)
    db.flush()
    return user


def test_service_creates_user_owned_execution_and_immutable_snapshot(db_session):
    user = make_user(db_session, "service-owner@example.com")
    automation = Automation(
        user_id=user.id,
        name="Weekly review",
        trigger_type="manual",
        action_type="create_task",
        action_label="Review this week",
    )
    db_session.add(automation)
    db_session.flush()

    execution = create_automation_execution(
        db_session, user_id=user.id, automation_id=automation.id, idempotency_key="request-1"
    )
    snapshot = dict(execution.action_snapshot)
    db_session.commit()

    automation.name = "Renamed review"
    automation.action_label = "Different task"
    automation.definition_version += 1
    db_session.commit()
    db_session.refresh(execution)

    assert execution.user_id == user.id
    assert execution.status == "queued"
    assert execution.definition_version == 1
    assert execution.max_attempts == DEFAULT_MAX_ATTEMPTS == 3
    assert execution.action_snapshot == {
        "action_type": "create_task",
        "title": "Review this week",
    }
    assert execution.action_snapshot == snapshot


def test_service_uses_current_automation_name_for_activity_snapshot(db_session):
    user = make_user(db_session, "activity-snapshot@example.com")
    automation = Automation(
        user_id=user.id,
        name="Activity rule",
        trigger_type="manual",
        action_type="record_activity",
    )
    db_session.add(automation)
    db_session.flush()

    execution = create_automation_execution(
        db_session, user_id=user.id, automation_id=automation.id, idempotency_key="activity-request"
    )

    assert execution.action_snapshot == {
        "action_type": "record_activity",
        "automation_name": "Activity rule",
    }


def test_service_rejects_cross_user_automation_without_creating_execution(db_session):
    owner = make_user(db_session, "real-owner@example.com")
    caller = make_user(db_session, "other-caller@example.com")
    automation = Automation(
        user_id=owner.id,
        name="Private automation",
        trigger_type="manual",
        action_type="record_activity",
    )
    db_session.add(automation)
    db_session.flush()

    with pytest.raises(ExecutionServiceError) as raised:
        create_automation_execution(
            db_session,
            user_id=caller.id,
            automation_id=automation.id,
            idempotency_key="wrong-owner",
        )

    assert raised.value.category == ExecutionErrorCategory.AUTOMATION_UNAVAILABLE
    assert db_session.query(AutomationExecution).count() == 0


def test_service_returns_existing_execution_for_same_idempotency_key(db_session):
    user = make_user(db_session, "idempotent-service@example.com")
    automation = Automation(
        user_id=user.id,
        name="Idempotent rule",
        trigger_type="manual",
        action_type="record_activity",
    )
    db_session.add(automation)
    db_session.flush()

    first = create_automation_execution(
        db_session, user_id=user.id, automation_id=automation.id, idempotency_key="same-request"
    )
    second = create_automation_execution(
        db_session, user_id=user.id, automation_id=automation.id, idempotency_key="same-request"
    )
    db_session.commit()

    assert first.id == second.id
    assert first.run_sequence == second.run_sequence == 1
    assert automation.run_sequence == 1
    assert db_session.query(AutomationExecution).count() == 1


@pytest.mark.parametrize("value", [0, -1, MAX_AUTOMATION_ATTEMPTS + 1, True, "3"])
def test_max_attempts_rejects_invalid_values(value):
    with pytest.raises(ExecutionServiceError):
        validate_max_attempts(value)


def test_max_attempts_accepts_explicit_operational_range():
    assert validate_max_attempts(1) == 1
    assert validate_max_attempts(DEFAULT_MAX_ATTEMPTS) == 3
    assert validate_max_attempts(MAX_AUTOMATION_ATTEMPTS) == 10


@pytest.mark.parametrize("max_attempts", [0, MAX_AUTOMATION_ATTEMPTS + 1])
def test_max_attempts_operational_bounds_are_enforced_by_database(db_session, max_attempts):
    user = make_user(db_session, f"db-max-{max_attempts}@example.com")
    automation = Automation(
        user_id=user.id,
        name="Bounded attempts",
        trigger_type="manual",
        action_type="record_activity",
    )
    db_session.add(automation)
    db_session.flush()
    now = datetime.now(timezone.utc)
    db_session.add(
        AutomationExecution(
            user_id=user.id,
            automation_id=automation.id,
            status="queued",
            trigger_type="manual",
            definition_version=1,
            idempotency_key="out-of-range",
            triggered_at=now,
            created_at=now,
            available_at=now,
            max_attempts=max_attempts,
            action_snapshot={"action_type": "record_activity"},
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_service_rejects_disabled_and_unimplemented_triggers(db_session):
    user = make_user(db_session, "unavailable-service@example.com")
    disabled = Automation(
        user_id=user.id,
        name="Disabled",
        trigger_type="manual",
        action_type="record_activity",
        is_enabled=False,
    )
    planned = Automation(
        user_id=user.id,
        name="Planned schedule",
        trigger_type="schedule_planned",
        action_type="record_activity",
    )
    db_session.add_all([disabled, planned])
    db_session.flush()

    with pytest.raises(ExecutionServiceError) as disabled_error:
        create_automation_execution(
            db_session, user_id=user.id, automation_id=disabled.id, idempotency_key="disabled"
        )
    with pytest.raises(ExecutionServiceError) as trigger_error:
        create_automation_execution(
            db_session, user_id=user.id, automation_id=planned.id, idempotency_key="planned"
        )

    assert disabled_error.value.category == ExecutionErrorCategory.AUTOMATION_DISABLED
    assert trigger_error.value.category == ExecutionErrorCategory.UNSUPPORTED_TRIGGER
    assert db_session.query(AutomationExecution).count() == 0


@pytest.mark.parametrize(
    ("current", "next_status"),
    [
        ("queued", "running"),
        ("queued", "failed"),
        ("queued", "cancelled"),
        ("running", "succeeded"),
        ("running", "retrying"),
        ("running", "queued"),
        ("retrying", "running"),
        ("retrying", "failed"),
    ],
)
def test_execution_transition_validator_accepts_legal_transitions(current, next_status):
    validate_transition(current, next_status)


@pytest.mark.parametrize(
    ("current", "next_status"),
    [
        ("queued", "succeeded"),
        ("succeeded", "running"),
        ("failed", "retrying"),
        ("cancelled", "queued"),
    ],
)
def test_execution_transition_validator_rejects_illegal_transitions(current, next_status):
    with pytest.raises(InvalidExecutionTransition):
        validate_transition(current, next_status)


def test_safe_error_serialization_omits_raw_detail_and_bounds_summary():
    secret_detail = "password=super-secret-token"
    payload = safe_error_payload(ExecutionErrorCategory.EXECUTION_FAILED, secret_detail)
    unknown = safe_error_payload("unknown-category", secret_detail)

    assert payload == {
        "error_category": "execution_failed",
        "error_summary": "The automation execution failed.",
    }
    assert len(payload["error_summary"]) <= 500
    assert secret_detail not in str(payload)
    assert unknown["error_category"] == "internal_error"


def test_automation_patch_increments_version_only_for_semantic_change(client, db_session):
    registered = client.post(
        "/auth/register",
        json={"email": "version-owner@example.com", "password": "SecurePassword123"},
    )
    assert registered.status_code == 201
    login = client.post(
        "/auth/login",
        data={"username": "version-owner@example.com", "password": "SecurePassword123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = client.post(
        "/automations/",
        headers=headers,
        json={"name": "Versioned rule", "trigger_type": "manual", "action_type": "record_activity"},
    )
    assert created.status_code == 201
    automation_id = created.json()["id"]
    automation = db_session.get(Automation, automation_id)
    assert automation.definition_version == 1

    unchanged = client.patch(
        f"/automations/{automation_id}", headers=headers, json={"is_enabled": False}
    )
    assert unchanged.status_code == 200
    assert automation.definition_version == 1
    changed = client.patch(
        f"/automations/{automation_id}", headers=headers, json={"action_label": "New label"}
    )

    assert changed.status_code == 200
    assert automation.definition_version == 2
