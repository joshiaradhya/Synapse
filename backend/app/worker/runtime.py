"""Worker lifecycle. The API never imports or starts this loop."""

from concurrent.futures import Future, ThreadPoolExecutor, wait
import logging
import time
from uuid import UUID, uuid4
import threading

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import text

from backend.app.config import settings
from backend.app.database import SessionLocal
from backend.app.observability import log_event
from backend.app.services.automation_worker import (
    ClaimedExecution,
    RecoveryCursor,
    claim_one,
    execute_claim,
    recover_expired_batch,
    renew_lease,
)
from backend.app.services.automation_workers import (
    WORKER_ACTIONS,
    WORKER_REGISTRY_VERSION,
    WORKER_SCHEMA_REVISION,
    heartbeat_worker,
    register_starting_worker,
    update_worker_state,
    verify_schema_revision,
)

logger = logging.getLogger("synapse.worker")


def _event(level: int, event: str, worker_id: UUID, **fields) -> None:
    log_event(logger, level, event, service="synapse-worker", worker_id=str(worker_id), **fields)


def _startup_ready(worker_id: UUID, stop: threading.Event) -> bool:
    delay = settings.worker_poll_seconds
    while not stop.is_set():
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            register_starting_worker(db, worker_id)
            if verify_schema_revision(db):
                _event(logging.INFO, "worker_schema_compatible", worker_id,
                       schema_revision=WORKER_SCHEMA_REVISION, registry_version=WORKER_REGISTRY_VERSION)
                return True
            _event(logging.WARNING, "worker_schema_incompatible", worker_id,
                   schema_revision=WORKER_SCHEMA_REVISION)
        except Exception as exc:
            db.rollback()
            _event(logging.WARNING, "worker_startup_waiting", worker_id,
                   error_category=type(exc).__name__)
        finally:
            db.close()
        stop.wait(delay)
        delay = min(settings.worker_poll_max_seconds, delay * 2)
    return False


def _execute(claim: ClaimedExecution) -> None:
    db = SessionLocal()
    try:
        result = execute_claim(db, claim)
        _event(logging.INFO, "worker_dispatch_complete", claim.worker_id,
               execution_id=claim.execution_id, attempt_number=claim.attempt_number,
               execution_status=result or "ownership_lost")
    finally:
        db.close()


def _renew(claim: ClaimedExecution) -> bool | None:
    db = SessionLocal()
    try:
        return renew_lease(db, claim)
    finally:
        db.close()


def _claim(worker_id: UUID) -> ClaimedExecution | None:
    db = SessionLocal()
    try:
        return claim_one(db, worker_id)
    finally:
        db.close()


def _recover_expired_batch(cursor: RecoveryCursor | None) -> tuple[int, RecoveryCursor | None]:
    db = SessionLocal()
    try:
        return recover_expired_batch(db, cursor)
    finally:
        db.close()


def run_worker(stop: threading.Event) -> None:
    worker_id = uuid4()
    if not _startup_ready(worker_id, stop):
        return
    executor = ThreadPoolExecutor(max_workers=settings.worker_concurrency, thread_name_prefix="synapse-automation")
    active: dict[Future, tuple[ClaimedExecution, float]] = {}
    last_registry_heartbeat = 0.0
    last_recovery = 0.0
    recovery_cursor: RecoveryCursor | None = None
    idle_delay = settings.worker_poll_seconds
    try:
        db = SessionLocal()
        try:
            update_worker_state(db, worker_id, "ready")
        finally:
            db.close()
        _event(logging.INFO, "worker_ready", worker_id, supported_actions=",".join(WORKER_ACTIONS))

        while not stop.is_set():
            now = time.monotonic()
            if now - last_registry_heartbeat >= settings.worker_heartbeat_seconds:
                db = SessionLocal()
                try:
                    if not heartbeat_worker(db, worker_id):
                        _event(logging.WARNING, "worker_registry_heartbeat_lost", worker_id)
                        stop.set()
                except SQLAlchemyError as exc:
                    db.rollback()
                    _event(logging.WARNING, "worker_database_unavailable", worker_id,
                           error_category=type(exc).__name__)
                finally:
                    db.close()
                last_registry_heartbeat = now

            for future, (claim, next_renewal) in list(active.items()):
                if future.done():
                    try:
                        future.result()
                    except Exception as exc:
                        _event(logging.ERROR, "worker_action_unhandled", worker_id,
                               execution_id=claim.execution_id, attempt_number=claim.attempt_number,
                               error_category=type(exc).__name__)
                    del active[future]
                    continue
                if now >= next_renewal:
                    try:
                        renewed = _renew(claim)
                        if renewed is False:
                            _event(logging.WARNING, "worker_lease_lost", worker_id,
                                   execution_id=claim.execution_id, attempt_number=claim.attempt_number)
                        active[future] = (claim, now + settings.worker_heartbeat_seconds)
                    except SQLAlchemyError as exc:
                        _event(logging.WARNING, "worker_lease_heartbeat_failed", worker_id,
                               execution_id=claim.execution_id, attempt_number=claim.attempt_number,
                               error_category=type(exc).__name__)
                        active[future] = (claim, now + settings.worker_heartbeat_seconds)

            if now - last_recovery >= settings.worker_poll_seconds:
                try:
                    _, recovery_cursor = _recover_expired_batch(recovery_cursor)
                except SQLAlchemyError as exc:
                    _event(logging.WARNING, "worker_recovery_unavailable", worker_id,
                           error_category=type(exc).__name__)
                last_recovery = now

            while not stop.is_set() and len(active) < settings.worker_concurrency:
                try:
                    claim = _claim(worker_id)
                except SQLAlchemyError as exc:
                    _event(logging.WARNING, "worker_claim_unavailable", worker_id,
                           error_category=type(exc).__name__)
                    break
                if claim is None:
                    break
                _event(logging.INFO, "execution_claimed", worker_id,
                       execution_id=claim.execution_id, attempt_number=claim.attempt_number)
                future = executor.submit(_execute, claim)
                active[future] = (claim, time.monotonic() + settings.worker_heartbeat_seconds)
                idle_delay = settings.worker_poll_seconds

            if not active:
                stop.wait(idle_delay)
                idle_delay = min(settings.worker_poll_max_seconds, idle_delay * 1.5)
            else:
                stop.wait(0.25)
    finally:
        try:
            db = SessionLocal()
            try:
                update_worker_state(db, worker_id, "draining")
            finally:
                db.close()
        except Exception as exc:
            _event(logging.WARNING, "worker_drain_state_unavailable", worker_id,
                   error_category=type(exc).__name__)
        _event(logging.INFO, "worker_draining", worker_id, active_count=len(active))
        deadline = time.monotonic() + settings.worker_shutdown_grace_seconds
        while active and time.monotonic() < deadline:
            done, _ = wait(tuple(active), timeout=0.25)
            for future in done:
                claim, _renew_at = active.pop(future)
                try:
                    future.result()
                except Exception as exc:
                    _event(logging.ERROR, "worker_action_unhandled", worker_id,
                           execution_id=claim.execution_id, attempt_number=claim.attempt_number,
                           error_category=type(exc).__name__)
        # Any remaining lease is deliberately left for stale recovery.
        executor.shutdown(wait=not active, cancel_futures=True)
