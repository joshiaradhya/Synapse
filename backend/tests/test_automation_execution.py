from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from backend.app.models import Automation, AutomationExecution, AutomationExecutionAttempt, User


def make_user(db, email):
    user = User(email=email, password_hash="test-hash")
    db.add(user)
    db.flush()
    return user


def execution_fields(user_id, automation_id, key, **overrides):
    now = datetime.now(timezone.utc)
    return {
        "user_id": user_id,
        "automation_id": automation_id,
        "status": "queued",
        "trigger_type": "manual",
        "definition_version": 1,
        "run_sequence": 1,
        "idempotency_key": key,
        "triggered_at": now,
        "created_at": now,
        "available_at": now,
        "max_attempts": 3,
        "action_snapshot": {"action_type": "record_activity"},
        **overrides,
    }


def test_execution_attempt_relationships_and_database_defaults(db_session):
    user = make_user(db_session, "execution@example.com")
    automation = Automation(user_id=user.id, name="Existing rule", trigger_type="manual", action_type="record_activity")
    db_session.add(automation)
    db_session.flush()
    execution = AutomationExecution(**execution_fields(user.id, automation.id, "manual-req-1"))
    db_session.add(execution)
    db_session.flush()
    attempt = AutomationExecutionAttempt(
        execution_id=execution.id, attempt_number=1, started_at=datetime.now(timezone.utc), status="running"
    )
    db_session.add(attempt)
    db_session.commit()
    db_session.refresh(execution)

    assert execution.automation.id == automation.id
    assert execution.attempt_count == 0
    assert execution.max_attempts == 3
    assert execution.action_snapshot == {"action_type": "record_activity"}
    assert execution.created_at is not None
    assert execution.attempts[0].attempt_number == 1
    assert attempt.status == "running"


def test_execution_rejects_automation_from_another_user(db_session):
    user_a = make_user(db_session, "owner-a@example.com")
    user_b = make_user(db_session, "owner-b@example.com")
    automation = Automation(user_id=user_a.id, name="A rule", trigger_type="manual", action_type="record_activity")
    db_session.add(automation)
    db_session.flush()
    db_session.add(AutomationExecution(**execution_fields(user_b.id, automation.id, "cross-user")))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_retry_lineage_cannot_cross_user_or_automation(db_session):
    owner = make_user(db_session, "retry-owner@example.com")
    other = make_user(db_session, "retry-other@example.com")
    first_automation = Automation(user_id=owner.id, name="First", trigger_type="manual", action_type="record_activity")
    other_automation = Automation(user_id=other.id, name="Other", trigger_type="manual", action_type="record_activity")
    db_session.add_all([first_automation, other_automation])
    db_session.flush()
    original = AutomationExecution(**execution_fields(owner.id, first_automation.id, "original"))
    db_session.add(original)
    db_session.flush()

    cross_owner_retry = AutomationExecution(
        **execution_fields(other.id, other_automation.id, "cross-owner-retry", retry_of_execution_id=original.id)
    )
    db_session.add(cross_owner_retry)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_execution_idempotency_is_unique_per_user_and_automation(db_session):
    user = make_user(db_session, "idempotent@example.com")
    automation = Automation(user_id=user.id, name="Rule", trigger_type="manual", action_type="record_activity")
    db_session.add(automation)
    db_session.flush()
    db_session.add(AutomationExecution(**execution_fields(user.id, automation.id, "same-key")))
    db_session.commit()
    db_session.add(AutomationExecution(**execution_fields(user.id, automation.id, "same-key", run_sequence=2)))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
    assert _execution_count(db_session) == 1


def test_retry_lineage_allows_only_one_direct_child(db_session):
    user = make_user(db_session, "linear-retry@example.com")
    automation = Automation(user_id=user.id, name="Linear retries", trigger_type="manual", action_type="record_activity")
    db_session.add(automation)
    db_session.flush()
    parent = AutomationExecution(**execution_fields(user.id, automation.id, "parent"))
    db_session.add(parent)
    db_session.flush()
    child = AutomationExecution(**execution_fields(
        user.id, automation.id, "child-1", run_sequence=2, retry_of_execution_id=parent.id
    ))
    db_session.add(child)
    db_session.commit()
    duplicate = AutomationExecution(**execution_fields(
        user.id, automation.id, "child-2", run_sequence=3, retry_of_execution_id=parent.id
    ))
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_execution_required_payload_fields_are_database_enforced(db_session):
    user = make_user(db_session, "required-fields@example.com")
    automation = Automation(user_id=user.id, name="Rule", trigger_type="manual", action_type="record_activity")
    db_session.add(automation)
    db_session.flush()
    fields = execution_fields(user.id, automation.id, "missing-snapshot")
    fields.pop("action_snapshot")
    db_session.add(AutomationExecution(**fields))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def _execution_count(db_session):
    return db_session.query(AutomationExecution).count()


@pytest.mark.parametrize(
    "overrides",
    [
        {"status": "unknown"},
        {"max_attempts": 0},
        {"status": "running"},
    ],
)
def test_execution_checks_status_attempts_and_lease_state(db_session, overrides):
    user = make_user(db_session, "constraints@example.com")
    automation = Automation(user_id=user.id, name="Rule", trigger_type="manual", action_type="record_activity")
    db_session.add(automation)
    db_session.flush()
    bad = AutomationExecution(**execution_fields(user.id, automation.id, "bad-state", **overrides))
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_execution_indexes_cover_claim_lease_and_history_queries():
    indexes = {index.name: index for index in AutomationExecution.__table__.indexes}
    assert {"ix_automation_executions_claim", "ix_automation_executions_stale_lease", "ix_automation_executions_history"} <= indexes.keys()
    assert "ix_automation_execution_attempts_lease" in {index.name for index in AutomationExecutionAttempt.__table__.indexes}


def test_attempt_number_is_unique_and_positive(db_session):
    user = make_user(db_session, "attempts@example.com")
    automation = Automation(user_id=user.id, name="Rule", trigger_type="manual", action_type="record_activity")
    db_session.add(automation)
    db_session.flush()
    execution = AutomationExecution(**execution_fields(user.id, automation.id, "attempt-key"))
    db_session.add(execution)
    db_session.flush()
    db_session.add_all([
        AutomationExecutionAttempt(execution_id=execution.id, attempt_number=1, started_at=datetime.now(timezone.utc), status="running"),
        AutomationExecutionAttempt(execution_id=execution.id, attempt_number=1, started_at=datetime.now(timezone.utc), status="running"),
    ])
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_attempt_count_cannot_exceed_total_attempt_limit(db_session):
    user = make_user(db_session, "attempt-bound@example.com")
    automation = Automation(user_id=user.id, name="Rule", trigger_type="manual", action_type="record_activity")
    db_session.add(automation)
    db_session.flush()
    db_session.add(
        AutomationExecution(
            **execution_fields(user.id, automation.id, "attempt-overflow", attempt_count=4, max_attempts=3)
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
