from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading
import time
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import OperationalError
from fastapi.testclient import TestClient

from backend.app.models import (
    ActivityEvent,
    Automation,
    AutomationExecution,
    AutomationExecutionAttempt,
    AutomationWorkerInstance,
    Task,
    User,
)
from backend.app.main import app
from backend.app.database import get_db
from backend.app.security import create_access_token
from backend.app.routers import workspace_ext
from backend.app.worker import runtime as worker_runtime
from backend.app.services import automation_worker
from backend.app.services.automation_worker import (
    claim_one,
    execute_claim,
    recover_expired_batch,
    renew_lease,
)
from backend.app.services.automation_execution import get_or_create_automation_execution
from backend.app.services.automation_workers import (
    WORKER_ACTIONS,
    WORKER_REGISTRY_VERSION,
    WORKER_SCHEMA_REVISION,
    lock_ready_worker,
    register_starting_worker,
    update_worker_state,
    verify_schema_revision,
)

pytestmark = pytest.mark.postgres


def _worker(factory, *, actions=None):
    worker_id = uuid4()
    db = factory()
    try:
        register_starting_worker(db, worker_id)
        if actions is not None:
            db.execute(
                update(AutomationWorkerInstance)
                .where(AutomationWorkerInstance.worker_id == worker_id)
                .values(supported_actions=actions)
            )
            db.commit()
        update_worker_state(db, worker_id, "ready")
    finally:
        db.close()
    return worker_id


def _execution(db, *, enabled=True, max_attempts=3, action="record_activity", title=None):
    user = User(email=f"{uuid4()}@example.com", password_hash="test-hash")
    db.add(user)
    db.flush()
    automation = Automation(
        user_id=user.id,
        name="PG worker rule",
        trigger_type="manual",
        action_type=action,
        action_label=title,
        is_enabled=enabled,
    )
    db.add(automation)
    db.flush()
    snapshot = (
        {"action_type": "create_task", "title": title or "Review"}
        if action == "create_task"
        else {"action_type": "record_activity", "automation_name": automation.name}
    )
    execution = AutomationExecution(
        user_id=user.id,
        automation_id=automation.id,
        status="queued",
        trigger_type="manual",
        definition_version=automation.definition_version,
        run_sequence=1,
        idempotency_key=str(uuid4()),
        triggered_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
        available_at=datetime.now(timezone.utc),
        max_attempts=max_attempts,
        action_snapshot=snapshot,
    )
    automation.run_sequence = 1
    db.add(execution)
    db.commit()
    db.refresh(execution)
    return user, automation, execution


def _expire_execution_leases(db, executions):
    execution_ids = [execution.id for execution in executions]
    expired_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.execute(
        update(AutomationExecution)
        .where(AutomationExecution.id.in_(execution_ids))
        .values(lease_expires_at=expired_at)
    )
    db.execute(
        update(AutomationExecutionAttempt)
        .where(AutomationExecutionAttempt.execution_id.in_(execution_ids))
        .values(lease_expires_at=expired_at)
    )
    db.commit()
    db.expire_all()


def _wait_for_postgres_lock_wait(factory, *, timeout=5):
    """Wait for an observed PostgreSQL lock waiter, not an assumed sleep."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        observer = factory()
        try:
            waiter = observer.scalar(
                text(
                    "SELECT EXISTS (SELECT 1 FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND pid <> pg_backend_pid() "
                    "AND wait_event_type = 'Lock')"
                )
            )
        finally:
            observer.close()
        if waiter:
            return True
        time.sleep(0.01)
    return False


def _wait_for_worker_state(factory, state, *, excluding=(), timeout=5):
    excluded = set(excluding)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        db = factory()
        try:
            worker_ids = set(
                db.scalars(
                    select(AutomationWorkerInstance.worker_id).where(
                        AutomationWorkerInstance.state == state
                    )
                ).all()
            )
        finally:
            db.close()
        new_ids = worker_ids - excluded
        if new_ids:
            return next(iter(new_ids))
        time.sleep(0.01)
    return None


def _install_postgres_app_db_override(factory):
    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db


def test_worker_readiness_requires_fresh_ready_compatible_registry(pg_db):
    assert verify_schema_revision(pg_db) is True
    worker_id = uuid4()
    register_starting_worker(pg_db, worker_id)
    assert lock_ready_worker(pg_db, "record_activity") is None
    pg_db.rollback()
    update_worker_state(pg_db, worker_id, "ready")
    assert lock_ready_worker(pg_db, "record_activity") is not None
    pg_db.rollback()
    assert lock_ready_worker(pg_db, "unsupported") is None
    pg_db.rollback()
    update_worker_state(pg_db, worker_id, "draining")
    assert lock_ready_worker(pg_db, "record_activity") is None
    pg_db.rollback()

    update_worker_state(pg_db, worker_id, "ready")
    pg_db.execute(
        update(AutomationWorkerInstance)
        .where(AutomationWorkerInstance.worker_id == worker_id)
        .values(heartbeat_at=func.clock_timestamp() - text("INTERVAL '2 minutes'"))
    )
    pg_db.commit()
    assert lock_ready_worker(pg_db, "record_activity") is None


def test_worker_readiness_rejects_registry_version_mismatch(pg_session_factory):
    worker_id = _worker(pg_session_factory)
    db = pg_session_factory()
    try:
        db.execute(
            update(AutomationWorkerInstance)
            .where(AutomationWorkerInstance.worker_id == worker_id)
            .values(registry_version="incompatible")
        )
        db.commit()
        assert lock_ready_worker(db, "record_activity") is None
    finally:
        db.close()


def test_worker_process_starts_drains_and_restarts_with_new_identity(
    pg_session_factory, monkeypatch
):
    monkeypatch.setattr(worker_runtime, "SessionLocal", pg_session_factory)

    def start_process():
        stop = threading.Event()
        errors = []

        def target():
            try:
                worker_runtime.run_worker(stop)
            except Exception as exc:  # surfaced in the test thread below
                errors.append(exc)

        thread = threading.Thread(target=target)
        thread.start()
        return stop, thread, errors

    stop_first, first_thread, first_errors = start_process()
    first_id = _wait_for_worker_state(pg_session_factory, "ready")
    assert first_id is not None
    stop_first.set()
    first_thread.join(timeout=5)
    assert not first_thread.is_alive()
    assert first_errors == []

    db = pg_session_factory()
    try:
        assert db.get(AutomationWorkerInstance, first_id).state == "draining"
    finally:
        db.close()

    stop_second, second_thread, second_errors = start_process()
    second_id = _wait_for_worker_state(
        pg_session_factory, "ready", excluding={first_id}
    )
    assert second_id is not None and second_id != first_id
    stop_second.set()
    second_thread.join(timeout=5)
    assert not second_thread.is_alive()
    assert second_errors == []

    db = pg_session_factory()
    try:
        assert db.get(AutomationWorkerInstance, second_id).state == "draining"
    finally:
        db.close()


def test_drain_waits_for_short_readiness_lock(pg_session_factory):
    worker_id = _worker(pg_session_factory)
    reader = pg_session_factory()
    assert lock_ready_worker(reader, "record_activity") is not None
    finished = threading.Event()

    def drain():
        db = pg_session_factory()
        try:
            update_worker_state(db, worker_id, "draining")
            finished.set()
        finally:
            db.close()

    thread = threading.Thread(target=drain)
    thread.start()
    assert _wait_for_postgres_lock_wait(pg_session_factory)
    assert not finished.is_set()
    reader.rollback()
    thread.join(timeout=3)
    assert finished.is_set()


def test_concurrent_same_key_service_calls_create_one_execution(pg_session_factory, pg_db):
    user = User(email=f"{uuid4()}@example.com", password_hash="test-hash")
    pg_db.add(user)
    pg_db.flush()
    automation = Automation(user_id=user.id, name="Idempotent PG", trigger_type="manual", action_type="record_activity")
    pg_db.add(automation)
    pg_db.commit()
    key = str(uuid4())
    barrier = threading.Barrier(2)

    def create_one():
        db = pg_session_factory()
        try:
            barrier.wait(timeout=5)
            execution, replay = get_or_create_automation_execution(
                db, user_id=user.id, automation_id=automation.id, idempotency_key=key
            )
            db.commit()
            return execution.id, replay
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(create_one) for _ in range(2)]
        resolved = [item.result(timeout=8) for item in results]
    assert resolved[0][0] == resolved[1][0]
    pg_db.expire_all()
    assert pg_db.scalar(select(func.count()).select_from(AutomationExecution)) == 1
    assert pg_db.get(Automation, automation.id).run_sequence == 1


def test_concurrent_distinct_runs_allocate_distinct_sequences(pg_session_factory, pg_db):
    user = User(email=f"{uuid4()}@example.com", password_hash="test-hash")
    pg_db.add(user)
    pg_db.flush()
    automation = Automation(user_id=user.id, name="Sequence PG", trigger_type="manual", action_type="record_activity")
    pg_db.add(automation)
    pg_db.commit()
    automation_id = automation.id
    user_id = user.id
    barrier = threading.Barrier(2)

    def create_one():
        db = pg_session_factory()
        try:
            # Match the enqueue route's nonlocking pre-read before its ordered lock.
            db.scalar(select(Automation).where(Automation.id == automation_id))
            barrier.wait(timeout=5)
            execution = get_or_create_automation_execution(
                db, user_id=user_id, automation_id=automation_id, idempotency_key=str(uuid4())
            )[0]
            db.commit()
            return execution.run_sequence
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(create_one) for _ in range(2)]
        sequences = sorted(item.result(timeout=8) for item in results)
    assert sequences == [1, 2]
    pg_db.expire_all()
    assert pg_db.get(Automation, automation_id).run_sequence == 2


def test_enqueue_fails_closed_if_definition_changes_after_readiness(
    pg_session_factory, monkeypatch
):
    db = pg_session_factory()
    user = User(email=f"{uuid4()}@example.com", password_hash="test-hash")
    db.add(user)
    db.flush()
    automation = Automation(
        user_id=user.id,
        name="Readiness race",
        trigger_type="manual",
        action_type="record_activity",
    )
    db.add(automation)
    db.commit()
    automation_id, user_id = automation.id, user.id
    db.close()
    _worker(pg_session_factory, actions=["record_activity"])
    original_create = workspace_ext.get_or_create_automation_execution

    def edit_then_create(session, **kwargs):
        editor = pg_session_factory()
        try:
            editor.execute(
                update(Automation)
                .where(Automation.id == automation_id)
                .values(
                    action_type="create_task",
                    action_label="Changed action",
                    definition_version=Automation.definition_version + 1,
                )
            )
            editor.commit()
        finally:
            editor.close()
        return original_create(session, **kwargs)

    monkeypatch.setattr(workspace_ext, "get_or_create_automation_execution", edit_then_create)
    _install_postgres_app_db_override(pg_session_factory)
    try:
        headers = {
            "Authorization": f"Bearer {create_access_token(user_id)}",
            "Idempotency-Key": str(uuid4()),
        }
        with TestClient(app) as client:
            response = client.post(
                f"/automations/{automation_id}/executions", headers=headers
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["error_category"] == "worker_unavailable"
    check = pg_session_factory()
    try:
        assert check.scalar(select(func.count()).select_from(AutomationExecution)) == 0
        stored = check.get(Automation, automation_id)
        assert stored.run_sequence == 0
        assert stored.action_type == "create_task"
    finally:
        check.close()


def _concurrent_enqueue_request(automation_id, user_id, key, barrier):
    headers = {
        "Authorization": f"Bearer {create_access_token(user_id)}",
        "Idempotency-Key": key,
    }
    with TestClient(app) as client:
        barrier.wait(timeout=5)
        response = client.post(f"/automations/{automation_id}/executions", headers=headers)
        return response.status_code, response.json()


def _enqueue_test_automation(factory):
    db = factory()
    try:
        user = User(email=f"{uuid4()}@example.com", password_hash="test-hash")
        db.add(user)
        db.flush()
        automation = Automation(
            user_id=user.id,
            name="Concurrent enqueue",
            trigger_type="manual",
            action_type="record_activity",
        )
        db.add(automation)
        db.commit()
        return user.id, automation.id
    finally:
        db.close()


def test_concurrent_same_key_enqueue_api_replays_one_execution(pg_session_factory):
    user_id, automation_id = _enqueue_test_automation(pg_session_factory)
    _worker(pg_session_factory)
    _install_postgres_app_db_override(pg_session_factory)
    barrier = threading.Barrier(2)
    key = str(uuid4())
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [
                pool.submit(_concurrent_enqueue_request, automation_id, user_id, key, barrier)
                for _ in range(2)
            ]
            results = [request.result(timeout=10) for request in requests]
    finally:
        app.dependency_overrides.clear()

    assert sorted(status for status, _body in results) == [200, 202]
    assert len({body["execution_id"] for _status, body in results}) == 1
    check = pg_session_factory()
    try:
        assert check.scalar(select(func.count()).select_from(AutomationExecution)) == 1
        assert check.get(Automation, automation_id).run_sequence == 1
    finally:
        check.close()


def test_concurrent_retry_requests_preserve_linear_idempotent_child(pg_session_factory, pg_db):
    user, automation, source = _execution(pg_db, action="record_activity")
    setup = pg_session_factory()
    try:
        source = setup.get(AutomationExecution, source.id)
        source.status = "failed"
        source.finished_at = datetime.now(timezone.utc)
        source.error_category = "execution_failed"
        source.error_summary = "The automation execution failed."
        setup.commit()
    finally:
        setup.close()
    _worker(pg_session_factory)
    _install_postgres_app_db_override(pg_session_factory)
    barrier = threading.Barrier(2)
    key = str(uuid4())

    def retry_request():
        barrier.wait(timeout=5)
        headers = {"Authorization": f"Bearer {create_access_token(user.id)}", "Idempotency-Key": key}
        with TestClient(app) as client:
            response = client.post(
                f"/automations/{automation.id}/executions/{source.id}/retry", headers=headers
            )
            return response.status_code, response.json()

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(retry_request) for _ in range(2)]
            responses = [future.result(timeout=10) for future in results]
    finally:
        app.dependency_overrides.clear()
    assert sorted(status for status, _body in responses) == [200, 202]
    assert len({body["execution_id"] for _status, body in responses}) == 1
    check = pg_session_factory()
    try:
        source = check.get(AutomationExecution, source.id)
        children = check.scalars(select(AutomationExecution).where(
            AutomationExecution.retry_of_execution_id == source.id
        )).all()
        assert len(children) == 1
        assert children[0].action_snapshot == source.action_snapshot
        assert children[0].definition_version == source.definition_version
    finally:
        check.close()


def test_cancelled_queued_execution_cannot_be_claimed(pg_session_factory, pg_db):
    user, automation, execution = _execution(pg_db, action="record_activity")
    _install_postgres_app_db_override(pg_session_factory)
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    try:
        with TestClient(app) as client:
            response = client.post(
                f"/automations/{automation.id}/executions/{execution.id}/cancel", headers=headers
            )
        assert response.status_code == 200
        assert response.json()["status"] == "cancelled"
        worker_id = _worker(pg_session_factory)
        db = pg_session_factory()
        try:
            assert claim_one(db, worker_id) is None
            db.expire_all()
            assert db.get(AutomationExecution, execution.id).status == "cancelled"
            assert db.scalar(select(func.count()).select_from(AutomationExecutionAttempt)) == 0
        finally:
            db.close()
    finally:
        app.dependency_overrides.clear()


def test_concurrent_worker_claim_and_cancel_have_one_serialized_winner(pg_session_factory, pg_db):
    user, automation, execution = _execution(pg_db, action="record_activity")
    worker_id = _worker(pg_session_factory)
    _install_postgres_app_db_override(pg_session_factory)
    barrier = threading.Barrier(2)

    def claim():
        db = pg_session_factory()
        try:
            barrier.wait(timeout=5)
            return claim_one(db, worker_id)
        finally:
            db.close()

    def cancel():
        barrier.wait(timeout=5)
        with TestClient(app) as client:
            return client.post(
                f"/automations/{automation.id}/executions/{execution.id}/cancel",
                headers={"Authorization": f"Bearer {create_access_token(user.id)}"},
            )

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            claim_future = pool.submit(claim)
            cancel_future = pool.submit(cancel)
            claimed = claim_future.result(timeout=10)
            cancelled = cancel_future.result(timeout=10)
    finally:
        app.dependency_overrides.clear()

    check = pg_session_factory()
    try:
        current = check.get(AutomationExecution, execution.id)
        attempts = check.scalar(select(func.count()).select_from(AutomationExecutionAttempt))
        if cancelled.status_code == 200:
            assert cancelled.json()["status"] == "cancelled"
            assert claimed is None
            assert current.status == "cancelled"
            assert attempts == 0
        else:
            assert cancelled.status_code == 409
            assert claimed is not None and claimed.execution_id == execution.id
            assert current.status == "running"
            assert attempts == 1
    finally:
        check.close()


def test_history_keyset_pagination_is_stable_when_new_execution_is_inserted(
    pg_session_factory, pg_db
):
    user, automation, first_row = _execution(pg_db, action="record_activity")
    stable_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    first_row.created_at = stable_time
    first_row.triggered_at = stable_time
    first_row.available_at = stable_time
    automation.run_sequence = 3
    original_rows = [first_row]
    for sequence in (2, 3):
        row = AutomationExecution(
            user_id=user.id,
            automation_id=automation.id,
            status="queued",
            trigger_type="manual",
            definition_version=automation.definition_version,
            run_sequence=sequence,
            idempotency_key=str(uuid4()),
            triggered_at=stable_time,
            created_at=stable_time,
            available_at=stable_time,
            max_attempts=3,
            action_snapshot={"action_type": "record_activity", "automation_name": automation.name},
            automation_name_snapshot=automation.name,
        )
        pg_db.add(row)
        original_rows.append(row)
    pg_db.commit()
    original_ids = sorted((row.id for row in original_rows), reverse=True)

    _install_postgres_app_db_override(pg_session_factory)
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    try:
        with TestClient(app) as client:
            first_page = client.get("/automations/executions?limit=1", headers=headers)
            assert first_page.status_code == 200
            assert first_page.json()["items"][0]["execution_id"] == str(original_ids[0])

            inserted_after_page = AutomationExecution(
                user_id=user.id,
                automation_id=automation.id,
                status="queued",
                trigger_type="manual",
                definition_version=automation.definition_version,
                run_sequence=4,
                idempotency_key=str(uuid4()),
                triggered_at=stable_time,
                created_at=stable_time,
                available_at=stable_time,
                max_attempts=3,
                action_snapshot={"action_type": "record_activity", "automation_name": automation.name},
                automation_name_snapshot=automation.name,
            )
            writer = pg_session_factory()
            try:
                stored_automation = writer.get(Automation, automation.id)
                stored_automation.run_sequence = 4
                writer.add(inserted_after_page)
                writer.commit()
                inserted_id = inserted_after_page.id
            finally:
                writer.close()

            cursor = first_page.json()["next_cursor"]
            second_page = client.get(
                f"/automations/executions?limit=1&cursor={cursor}", headers=headers
            )
            assert second_page.status_code == 200
            assert second_page.json()["items"][0]["execution_id"] == str(original_ids[1])
            assert second_page.json()["items"][0]["execution_id"] != str(inserted_id)
            third_page = client.get(
                f"/automations/executions?limit=1&cursor={second_page.json()['next_cursor']}",
                headers=headers,
            )
            assert third_page.status_code == 200
            assert third_page.json()["items"][0]["execution_id"] == str(original_ids[2])
    finally:
        app.dependency_overrides.clear()


def test_concurrent_distinct_key_enqueue_api_allocates_sequences(pg_session_factory):
    user_id, automation_id = _enqueue_test_automation(pg_session_factory)
    _worker(pg_session_factory)
    _install_postgres_app_db_override(pg_session_factory)
    barrier = threading.Barrier(2)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [
                pool.submit(
                    _concurrent_enqueue_request,
                    automation_id,
                    user_id,
                    str(uuid4()),
                    barrier,
                )
                for _ in range(2)
            ]
            results = [request.result(timeout=10) for request in requests]
    finally:
        app.dependency_overrides.clear()

    assert [status for status, _body in results] == [202, 202]
    assert len({body["execution_id"] for _status, body in results}) == 2
    check = pg_session_factory()
    try:
        executions = check.scalars(
            select(AutomationExecution)
            .where(AutomationExecution.automation_id == automation_id)
            .order_by(AutomationExecution.run_sequence)
        ).all()
        assert [execution.run_sequence for execution in executions] == [1, 2]
        assert check.get(Automation, automation_id).run_sequence == 2
    finally:
        check.close()


def test_claims_create_one_attempt_and_two_workers_get_distinct_rows(pg_session_factory, pg_db):
    _user1, _auto1, first = _execution(pg_db)
    _user2, _auto2, second = _execution(pg_db)
    worker_one = _worker(pg_session_factory)
    worker_two = _worker(pg_session_factory)
    barrier = threading.Barrier(2)

    def claim_until_success(worker_id):
        barrier.wait(timeout=5)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            db = pg_session_factory()
            try:
                claim = claim_one(db, worker_id)
            finally:
                db.close()
            if claim is not None:
                return claim
            time.sleep(0.02)
        return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = [
            pool.submit(claim_until_success, worker_one),
            pool.submit(claim_until_success, worker_two),
        ]
        claimed = [future.result(timeout=8) for future in claims]

    assert all(claim is not None for claim in claimed)
    assert {claim.execution_id for claim in claimed} == {first.id, second.id}
    pg_db.expire_all()
    for execution_id in (first.id, second.id):
        execution = pg_db.get(AutomationExecution, execution_id)
        assert execution.status == "running"
        assert execution.attempt_count == 1
        assert pg_db.scalar(
            select(func.count()).select_from(AutomationExecutionAttempt).where(
                AutomationExecutionAttempt.execution_id == execution_id,
                AutomationExecutionAttempt.attempt_number == 1,
            )
        ) == 1


def test_skip_locked_does_not_wait_for_locked_automation(pg_session_factory, pg_db):
    _user1, automation, _execution_row = _execution(pg_db)
    _user2, _automation2, second = _execution(pg_db)
    worker_id = _worker(pg_session_factory)
    blocker = pg_session_factory()
    blocker.execute(select(Automation).where(Automation.id == automation.id).with_for_update())
    started = time.monotonic()
    claimant = pg_session_factory()
    try:
        claim = claim_one(claimant, worker_id)
    finally:
        claimant.close()
        blocker.rollback()
        blocker.close()
    assert time.monotonic() - started < 1
    assert claim is not None and claim.execution_id == second.id


def test_lease_fencing_and_stale_recovery_are_bounded(pg_session_factory, pg_db):
    _user, _automation, execution = _execution(pg_db, max_attempts=2)
    worker_id = _worker(pg_session_factory)
    first = claim_one(pg_db, worker_id)
    assert first is not None and first.execution_id == execution.id
    assert renew_lease(pg_db, first) is True

    pg_db.execute(
        update(AutomationExecution)
        .where(AutomationExecution.id == execution.id)
        .values(lease_expires_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
    )
    pg_db.execute(
        update(AutomationExecutionAttempt)
        .where(AutomationExecutionAttempt.execution_id == execution.id)
        .values(lease_expires_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
    )
    pg_db.commit()
    assert renew_lease(pg_db, first) is False
    assert recover_expired_batch(pg_db)[0] == 1
    pg_db.expire_all()
    stored = pg_db.get(AutomationExecution, execution.id)
    assert stored.status == "retrying"
    assert stored.attempt_count == 1
    assert pg_db.scalar(select(AutomationExecutionAttempt.status).where(
        AutomationExecutionAttempt.execution_id == execution.id,
        AutomationExecutionAttempt.attempt_number == 1,
    )) == "abandoned"

    pg_db.execute(
        update(AutomationExecution)
        .where(AutomationExecution.id == execution.id)
        .values(available_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
    )
    pg_db.commit()
    second = claim_one(pg_db, worker_id)
    assert second is not None and second.attempt_number == 2
    execute_claim(pg_db, first)  # stale generation cannot finalize attempt two
    pg_db.expire_all()
    assert pg_db.get(AutomationExecution, execution.id).status == "running"

    pg_db.execute(
        update(AutomationExecution)
        .where(AutomationExecution.id == execution.id)
        .values(lease_expires_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
    )
    pg_db.execute(
        update(AutomationExecutionAttempt)
        .where(AutomationExecutionAttempt.execution_id == execution.id,
               AutomationExecutionAttempt.attempt_number == 2)
        .values(lease_expires_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
    )
    pg_db.commit()
    assert recover_expired_batch(pg_db)[0] == 1
    pg_db.expire_all()
    assert pg_db.get(AutomationExecution, execution.id).status == "failed"
    assert pg_db.get(AutomationExecution, execution.id).attempt_count == 2


def test_recovery_skips_locked_oldest_and_recovers_other_candidates(pg_session_factory, pg_db):
    _user1, oldest_automation, oldest = _execution(pg_db, max_attempts=3)
    _user2, _other_automation, other = _execution(pg_db, max_attempts=3)
    worker_id = _worker(pg_session_factory)
    first_claim = claim_one(pg_db, worker_id)
    second_claim = claim_one(pg_db, worker_id)
    assert first_claim is not None and first_claim.execution_id == oldest.id
    assert second_claim is not None and second_claim.execution_id == other.id

    for execution in (oldest, other):
        pg_db.execute(
            update(AutomationExecution)
            .where(AutomationExecution.id == execution.id)
            .values(lease_expires_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
        )
        pg_db.execute(
            update(AutomationExecutionAttempt)
            .where(AutomationExecutionAttempt.execution_id == execution.id)
            .values(lease_expires_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
        )
    pg_db.commit()
    pg_db.expire_all()

    blocker = pg_session_factory()
    try:
        blocker.execute(
            select(Automation)
            .where(Automation.id == oldest_automation.id)
            .with_for_update()
        )

        recovered, cursor = recover_expired_batch(pg_db)
        assert recovered == 1
        pg_db.expire_all()
        assert pg_db.get(AutomationExecution, oldest.id).status == "running"
        assert pg_db.get(AutomationExecution, other.id).status == "retrying"

        blocker.rollback()
        assert recover_expired_batch(pg_db, cursor)[0] == 1
        pg_db.expire_all()
        assert pg_db.get(AutomationExecution, oldest.id).status == "retrying"
    finally:
        blocker.rollback()
        blocker.close()


def test_recovery_cursor_rotates_past_sustained_contention_over_32_candidates(
    pg_session_factory, pg_db
):
    executions = [_execution(pg_db, max_attempts=3) for _ in range(34)]
    worker_id = _worker(pg_session_factory)
    claims = [claim_one(pg_db, worker_id) for _ in executions]
    assert all(claim is not None for claim in claims)
    assert [claim.execution_id for claim in claims] == [row[2].id for row in executions]
    _expire_execution_leases(pg_db, [row[2] for row in executions])

    blocker = pg_session_factory()
    try:
        locked_automation_ids = [row[1].id for row in executions[:32]]
        locked = blocker.execute(
            select(Automation)
            .where(Automation.id.in_(locked_automation_ids))
            .order_by(Automation.id)
            .with_for_update()
        ).scalars().all()
        assert len(locked) == 32

        recovered, cursor = recover_expired_batch(pg_db)
        assert recovered == 0
        assert cursor is not None
        recovered, cursor = recover_expired_batch(pg_db, cursor)
        assert recovered == 2
        assert cursor is not None
        pg_db.expire_all()
        assert all(pg_db.get(AutomationExecution, row[2].id).status == "running" for row in executions[:32])
        assert all(pg_db.get(AutomationExecution, row[2].id).status == "retrying" for row in executions[32:])

        # Wrap once while contention remains: candidates are scanned once in
        # this sweep, then the cursor advances for the next one.
        recovered, cursor = recover_expired_batch(pg_db, cursor)
        assert recovered == 0
        assert cursor is not None

        blocker.rollback()
        recovered, _cursor = recover_expired_batch(pg_db, cursor)
        assert recovered == 32
        pg_db.expire_all()
        assert all(pg_db.get(AutomationExecution, row[2].id).status == "retrying" for row in executions)
    finally:
        blocker.rollback()
        blocker.close()


def test_competing_recovery_workers_recover_one_execution_once(pg_session_factory, pg_db):
    _user, _automation, execution = _execution(pg_db, max_attempts=3)
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    _expire_execution_leases(pg_db, [execution])
    barrier = threading.Barrier(2)

    def recover():
        db = pg_session_factory()
        try:
            barrier.wait(timeout=5)
            return recover_expired_batch(db)[0]
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(recover) for _ in range(2)]
        recovered_counts = [future.result(timeout=8) for future in futures]

    assert sum(recovered_counts) == 1
    pg_db.expire_all()
    assert pg_db.get(AutomationExecution, execution.id).status == "retrying"
    attempts = pg_db.scalars(
        select(AutomationExecutionAttempt).where(
            AutomationExecutionAttempt.execution_id == execution.id
        )
    ).all()
    assert len(attempts) == 1
    assert attempts[0].status == "abandoned"


def test_database_action_effect_and_success_state_commit_together(pg_session_factory, pg_db):
    user, _automation, execution = _execution(pg_db, action="create_task", title="Atomic task")
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    execute_claim(pg_db, claim)
    pg_db.expire_all()
    assert pg_db.get(AutomationExecution, execution.id).status == "succeeded"
    assert pg_db.scalar(select(Task).where(Task.user_id == user.id)).title == "Atomic task"
    assert pg_db.scalar(select(ActivityEvent).where(ActivityEvent.user_id == user.id)) is not None


def test_database_activity_action_completes(pg_session_factory, pg_db):
    user, _automation, execution = _execution(pg_db, action="record_activity")
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    execute_claim(pg_db, claim)
    pg_db.expire_all()
    assert pg_db.get(AutomationExecution, execution.id).status == "succeeded"
    assert pg_db.scalar(select(ActivityEvent).where(ActivityEvent.user_id == user.id)) is not None


def test_older_execution_does_not_overwrite_newer_run_summary(pg_session_factory, pg_db):
    _user, automation, execution = _execution(pg_db, action="record_activity")
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    automation.run_sequence = 2
    automation.last_status = "newer-run"
    newer_time = datetime.now(timezone.utc)
    automation.last_run_at = newer_time
    pg_db.commit()
    execute_claim(pg_db, claim)
    pg_db.expire_all()
    stored = pg_db.get(Automation, automation.id)
    assert stored.last_status == "newer-run"
    assert stored.last_run_at == newer_time
    assert pg_db.get(AutomationExecution, execution.id).status == "succeeded"


def test_disabled_after_claim_is_cancelled_before_action(pg_session_factory, pg_db):
    _user, automation, execution = _execution(pg_db, action="create_task")
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    automation.is_enabled = False
    pg_db.commit()
    execute_claim(pg_db, claim)
    pg_db.expire_all()
    assert pg_db.get(AutomationExecution, execution.id).status == "cancelled"
    assert pg_db.scalar(select(Task).where(Task.user_id == execution.user_id)) is None


def test_concurrent_disable_waits_for_active_database_action(
    pg_session_factory, pg_db, monkeypatch
):
    user, automation, execution = _execution(pg_db, action="create_task", title="Before disable")
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    entered_action = threading.Event()
    finish_action = threading.Event()
    original_execute = automation_worker.execute_action_snapshot

    def paused_action(*args, **kwargs):
        entered_action.set()
        assert finish_action.wait(timeout=5)
        return original_execute(*args, **kwargs)

    monkeypatch.setattr(automation_worker, "execute_action_snapshot", paused_action)
    _install_postgres_app_db_override(pg_session_factory)
    request_started = threading.Event()

    def disable_automation():
        request_started.set()
        headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
        with TestClient(app) as client:
            return client.patch(
                f"/automations/{automation.id}",
                headers=headers,
                json={"is_enabled": False},
            )

    worker_db = pg_session_factory()
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            action_future = pool.submit(execute_claim, worker_db, claim)
            assert entered_action.wait(timeout=5)
            disable_future = pool.submit(disable_automation)
            assert request_started.wait(timeout=5)
            assert _wait_for_postgres_lock_wait(pg_session_factory)
            finish_action.set()
            assert action_future.result(timeout=8) == "succeeded"
            response = disable_future.result(timeout=8)
        assert response.status_code == 200
    finally:
        finish_action.set()
        worker_db.close()
        app.dependency_overrides.clear()

    pg_db.expire_all()
    assert pg_db.get(Automation, automation.id).is_enabled is False
    assert pg_db.get(AutomationExecution, execution.id).status == "succeeded"
    assert pg_db.scalar(select(func.count()).select_from(Task).where(Task.user_id == user.id)) == 1


def test_sync_run_waits_for_durable_completion_and_wins_latest_summary(
    pg_session_factory, pg_db, monkeypatch
):
    user, automation, execution = _execution(pg_db, action="create_task", title="Two runs")
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    entered_action = threading.Event()
    finish_action = threading.Event()
    original_execute = automation_worker.execute_action_snapshot

    def paused_action(*args, **kwargs):
        entered_action.set()
        assert finish_action.wait(timeout=5)
        return original_execute(*args, **kwargs)

    monkeypatch.setattr(automation_worker, "execute_action_snapshot", paused_action)
    _install_postgres_app_db_override(pg_session_factory)
    request_started = threading.Event()

    def run_sync():
        request_started.set()
        headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
        with TestClient(app) as client:
            return client.post(f"/automations/{automation.id}/run", headers=headers)

    worker_db = pg_session_factory()
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            action_future = pool.submit(execute_claim, worker_db, claim)
            assert entered_action.wait(timeout=5)
            sync_future = pool.submit(run_sync)
            assert request_started.wait(timeout=5)
            assert _wait_for_postgres_lock_wait(pg_session_factory)
            finish_action.set()
            assert action_future.result(timeout=8) == "succeeded"
            response = sync_future.result(timeout=8)
        assert response.status_code == 200
        assert response.json()["last_status"] == "completed"
    finally:
        finish_action.set()
        worker_db.close()
        app.dependency_overrides.clear()

    pg_db.expire_all()
    stored = pg_db.get(Automation, automation.id)
    assert stored.run_sequence == 2
    assert stored.last_status == "completed"
    assert pg_db.get(AutomationExecution, execution.id).status == "succeeded"
    assert pg_db.scalar(select(func.count()).select_from(Task).where(Task.user_id == user.id)) == 2


def test_ambiguous_commit_does_not_repeat_committed_action(pg_session_factory, pg_db, monkeypatch):
    user, _automation, execution = _execution(pg_db, action="create_task", title="Commit once")
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    monkeypatch.setattr(automation_worker, "SessionLocal", pg_session_factory)
    db = pg_session_factory()
    original_commit = db.commit

    def commit_then_lose_ack():
        original_commit()
        raise RuntimeError("simulated lost acknowledgement")

    monkeypatch.setattr(db, "commit", commit_then_lose_ack)
    try:
        execute_claim(db, claim)
    finally:
        db.close()
    pg_db.expire_all()
    assert pg_db.get(AutomationExecution, execution.id).status == "succeeded"
    assert pg_db.scalar(select(func.count()).select_from(Task).where(Task.user_id == user.id)) == 1


def test_database_session_loss_is_recoverable(pg_session_factory, pg_db):
    _user, _automation, execution = _execution(pg_db)
    worker_id = _worker(pg_session_factory)
    db = pg_session_factory()
    claim = claim_one(db, worker_id)
    assert claim is not None and claim.execution_id == execution.id

    # Keep the worker's target connection checked out with an open transaction
    # so the terminator must use a different PostgreSQL backend connection.
    pid = db.scalar(text("SELECT pg_backend_pid()"))
    terminator = pg_session_factory()
    terminator_pid = terminator.scalar(text("SELECT pg_backend_pid()"))
    assert terminator_pid != pid
    assert terminator.scalar(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid}) is True
    terminator.commit()
    terminator.close()
    with pytest.raises(OperationalError):
        db.execute(text("SELECT 1"))
    db.close()

    # The committed claim survives worker session loss. Once its lease expires,
    # recovery can make it eligible for a fresh attempt.
    pg_db.execute(
        update(AutomationExecution)
        .where(AutomationExecution.id == execution.id)
        .values(lease_expires_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
    )
    pg_db.execute(
        update(AutomationExecutionAttempt)
        .where(AutomationExecutionAttempt.execution_id == execution.id)
        .values(lease_expires_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
    )
    pg_db.commit()
    # The fixture session still has the execution loaded from creation with its
    # original lease deadline. The UPDATE above bypassed the ORM identity map;
    # reload committed lease state before exercising recovery.
    pg_db.expire_all()
    assert recover_expired_batch(pg_db)[0] == 1
    pg_db.execute(
        update(AutomationExecution)
        .where(AutomationExecution.id == execution.id)
        .values(available_at=func.clock_timestamp() - text("INTERVAL '1 second'"))
    )
    pg_db.commit()
    # A replacement process with a different registry identity can recover the
    # committed stale execution after the previous worker's session is gone.
    restarted_worker_id = _worker(pg_session_factory)
    assert restarted_worker_id != worker_id
    recovered_claim = claim_one(pg_db, restarted_worker_id)
    assert recovered_claim is not None
    assert recovered_claim.execution_id == execution.id
    assert recovered_claim.attempt_number == 2


def test_worker_failure_is_retried_with_bounded_backoff(pg_session_factory, pg_db, monkeypatch):
    _user, _automation, execution = _execution(pg_db, max_attempts=3)
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    monkeypatch.setattr(automation_worker, "SessionLocal", pg_session_factory)
    automation_worker._record_failure(
        claim, automation_worker.ExecutionErrorCategory.EXECUTION_FAILED, retryable=True
    )
    pg_db.expire_all()
    stored = pg_db.get(AutomationExecution, execution.id)
    assert stored.status == "retrying"
    assert stored.available_at > datetime.now(timezone.utc)
    assert stored.available_at <= datetime.now(timezone.utc) + timedelta(seconds=6)


def test_worker_claim_respects_capacity_and_attempt_bound(pg_session_factory, pg_db):
    _user, _automation, execution = _execution(pg_db, max_attempts=1)
    worker_id = _worker(pg_session_factory)
    first = claim_one(pg_db, worker_id)
    assert first is not None
    assert claim_one(pg_db, worker_id) is None
    pg_db.expire_all()
    assert pg_db.get(AutomationExecution, execution.id).attempt_count == 1


def test_enqueue_api_uses_postgres_readiness_and_replays_without_worker(pg_session_factory):
    db = pg_session_factory()
    user = User(email=f"{uuid4()}@example.com", password_hash="test-hash")
    db.add(user)
    db.flush()
    automation = Automation(
        user_id=user.id,
        name="PG enqueue",
        trigger_type="manual",
        action_type="record_activity",
        is_enabled=True,
    )
    db.add(automation)
    db.commit()
    automation_id = automation.id
    user_id = user.id
    db.close()

    def override_get_db():
        session = pg_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    headers = {"Authorization": f"Bearer {create_access_token(user_id)}"}
    key = str(uuid4())
    try:
        with TestClient(app) as client:
            unavailable = client.post(
                f"/automations/{automation_id}/executions",
                headers={**headers, "Idempotency-Key": key},
            )
            assert unavailable.status_code == 503
            check = pg_session_factory()
            try:
                assert check.scalar(select(func.count()).select_from(AutomationExecution)) == 0
            finally:
                check.close()

            worker_id = _worker(pg_session_factory)
            accepted = client.post(
                f"/automations/{automation_id}/executions",
                headers={**headers, "Idempotency-Key": key},
            )
            assert accepted.status_code == 202
            assert accepted.headers["Location"].endswith(accepted.json()["execution_id"])
            drain_db = pg_session_factory()
            try:
                update_worker_state(drain_db, worker_id, "draining")
            finally:
                drain_db.close()
            replay = client.post(
                f"/automations/{automation_id}/executions",
                headers={**headers, "Idempotency-Key": key},
            )
            assert replay.status_code == 200
            assert replay.headers["Idempotency-Replayed"] == "true"
            assert replay.json()["execution_id"] == accepted.json()["execution_id"]
    finally:
        app.dependency_overrides.clear()


def test_injected_action_failure_rolls_back_effects_and_records_safe_failure(
    pg_session_factory, pg_db, monkeypatch
):
    user, _automation, execution = _execution(pg_db, action="create_task", title="Will rollback")
    worker_id = _worker(pg_session_factory)
    claim = claim_one(pg_db, worker_id)
    assert claim is not None
    monkeypatch.setattr(automation_worker, "SessionLocal", pg_session_factory)

    def fail_after_stage(db, *, user_id, automation_id, snapshot):
        db.add(Task(user_id=user_id, title="uncommitted", status="todo", priority="medium"))
        db.flush()
        raise RuntimeError("private row content")

    monkeypatch.setattr(automation_worker, "execute_action_snapshot", fail_after_stage)
    execute_claim(pg_db, claim)
    pg_db.expire_all()
    stored = pg_db.get(AutomationExecution, execution.id)
    assert stored.status == "failed"
    assert "private row content" not in (stored.error_summary or "")
    assert pg_db.scalar(select(Task).where(Task.user_id == user.id)) is None


def test_disabled_automation_is_cancelled_before_claim(pg_session_factory, pg_db):
    _user, _automation, execution = _execution(pg_db, enabled=False)
    worker_id = _worker(pg_session_factory)
    assert claim_one(pg_db, worker_id) is None
    pg_db.expire_all()
    stored = pg_db.get(AutomationExecution, execution.id)
    assert stored.status == "cancelled"
    assert stored.attempt_count == 0
