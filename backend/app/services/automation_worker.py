"""PostgreSQL claim, lease, recovery, and action transaction services."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import random
from uuid import UUID

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import SessionLocal
from backend.app.models.automation_execution import AutomationExecution, AutomationExecutionAttempt
from backend.app.models.automation_worker import AutomationWorkerInstance
from backend.app.models.workspace_ext import Automation
from backend.app.observability import log_event
from backend.app.services.automation_actions import AutomationActionError, execute_action_snapshot, validate_action_snapshot
from backend.app.services.automation_execution import (
    ExecutionErrorCategory,
    safe_error_payload,
    validate_transition,
)
from backend.app.services.automation_workers import WORKER_REGISTRY_VERSION, WORKER_SCHEMA_REVISION
from backend.app.services.notifications import create_notification_once
from backend.app.services.learning_signals import record_learning_signal

RECOVERY_SCAN_BATCH_SIZE = 32
RecoveryCursor = tuple[datetime, int]
logger = logging.getLogger("synapse.execution")


def _notify_terminal(db: Session, execution: AutomationExecution, status: str) -> None:
    if status not in {"succeeded", "failed", "cancelled"}:
        return
    create_notification_once(
        db,
        user_id=execution.user_id,
        event_key=f"automation-execution:{execution.id}:{status}",
        event_type={
            "succeeded": "automation.succeeded",
            "failed": "automation.failed",
            "cancelled": "automation.cancelled",
        }[status],
    )
    record_learning_signal(
        db,
        user_id=execution.user_id,
        signal_type="automation_outcome",
        source_type="automation_execution",
        source_ref=str(execution.id),
        signal_key=f"automation.{status}",
        outcome="positive" if status == "succeeded" else "negative" if status == "failed" else "neutral",
    )


@dataclass(frozen=True)
class ClaimedExecution:
    execution_id: int
    automation_id: int
    user_id: int
    attempt_number: int
    worker_id: UUID


def _db_now(db: Session):
    return db.scalar(select(func.clock_timestamp()))


def _set_transaction_limits(db: Session) -> None:
    db.execute(
        text("SELECT set_config('statement_timeout', :timeout, true)"),
        {"timeout": f"{settings.worker_action_timeout_seconds * 1000}ms"},
    )
    db.execute(text("SELECT set_config('lock_timeout', '5000ms', true)"))


def _worker_is_fresh(worker: AutomationWorkerInstance, action_type: str | None, now, stale_seconds: int) -> bool:
    return (
        worker.state == "ready"
        and worker.registry_version == WORKER_REGISTRY_VERSION
        and worker.schema_revision == WORKER_SCHEMA_REVISION
        and (action_type is None or action_type in (worker.supported_actions or []))
        and worker.heartbeat_at > now - timedelta(seconds=stale_seconds)
    )


def _publish_latest_summary(automation: Automation, execution: AutomationExecution, status: str, at) -> None:
    if automation.run_sequence == execution.run_sequence:
        automation.last_status = status
        automation.last_run_at = execution.started_at or execution.triggered_at or at


def _transition(execution: AutomationExecution, next_status: str) -> None:
    validate_transition(execution.status, next_status)
    execution.status = next_status


def _is_retryable_database_error(exc: DBAPIError) -> bool:
    sqlstate = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
    return bool(
        exc.connection_invalidated
        or (isinstance(sqlstate, str) and (sqlstate.startswith("08") or sqlstate in {"40001", "40P01", "55P03", "57014"}))
    )


def claim_one(db: Session, worker_id: UUID) -> ClaimedExecution | None:
    """Claim one candidate with lock order worker registry -> automation -> execution -> attempt."""
    candidates = db.execute(
        select(
            AutomationExecution.id,
            AutomationExecution.automation_id,
            AutomationExecution.user_id,
            AutomationExecution.action_snapshot,
        )
        .where(
            AutomationExecution.status.in_(("queued", "retrying")),
            AutomationExecution.available_at <= func.clock_timestamp(),
            AutomationExecution.attempt_count < AutomationExecution.max_attempts,
        )
        .order_by(
            AutomationExecution.available_at,
            AutomationExecution.created_at,
            AutomationExecution.id,
        )
        .limit(32)
    ).all()
    if not candidates:
        db.rollback()
        return None

    worker = db.scalar(
        select(AutomationWorkerInstance)
        .where(AutomationWorkerInstance.worker_id == worker_id)
        .with_for_update(read=True)
    )
    if worker is None or worker.state != "ready":
        db.rollback()
        return None
    now = _db_now(db)
    if not _worker_is_fresh(worker, None, now, settings.worker_readiness_stale_seconds):
        db.rollback()
        return None

    for candidate in candidates:
        # Failed candidates roll back to a savepoint so their row locks do not
        # survive while another Automation ID is considered.
        nested = db.begin_nested()
        automation = db.scalar(
            select(Automation)
            .where(Automation.id == candidate.automation_id, Automation.user_id == candidate.user_id)
            .with_for_update(skip_locked=True)
        )
        if automation is None:
            nested.rollback()
            continue
        execution = db.scalar(
            select(AutomationExecution)
            .where(AutomationExecution.id == candidate.id)
            .with_for_update(skip_locked=True)
        )
        if (
            execution is None
            or execution.status not in {"queued", "retrying"}
            or execution.available_at > now
            or execution.attempt_count >= execution.max_attempts
        ):
            nested.rollback()
            continue

        try:
            _, action_config = validate_action_snapshot(execution.action_snapshot)
            action_type = action_config.action_type
        except AutomationActionError:
            action_type = ""
        if not automation.is_enabled:
            _transition(execution, "cancelled")
            execution.finished_at = now
            payload = safe_error_payload(ExecutionErrorCategory.CANCELLED)
            execution.error_category = payload["error_category"]
            execution.error_summary = payload["error_summary"]
            _publish_latest_summary(automation, execution, "cancelled", now)
            _notify_terminal(db, execution, "cancelled")
            nested.commit()
            db.commit()
            log_event(logger, logging.INFO, "execution_cancelled", execution_id=str(execution.id),
                      automation_id=str(execution.automation_id), execution_status="cancelled",
                      error_category=payload["error_category"])
            return None
        if not action_type or action_type not in (worker.supported_actions or []):
            _transition(execution, "failed")
            execution.finished_at = now
            payload = safe_error_payload(ExecutionErrorCategory.UNSUPPORTED_ACTION)
            execution.error_category = payload["error_category"]
            execution.error_summary = payload["error_summary"]
            _publish_latest_summary(automation, execution, "failed", now)
            _notify_terminal(db, execution, "failed")
            nested.commit()
            db.commit()
            log_event(logger, logging.WARNING, "execution_failed", execution_id=str(execution.id),
                      automation_id=str(execution.automation_id), execution_status="failed",
                      error_category=payload["error_category"])
            return None

        attempt_number = execution.attempt_count + 1
        expires_at = now + timedelta(seconds=settings.worker_lease_seconds)
        _transition(execution, "running")
        execution.attempt_count = attempt_number
        execution.started_at = execution.started_at or now
        execution.lease_owner = str(worker_id)
        execution.lease_expires_at = expires_at
        execution.heartbeat_at = now
        db.add(
            AutomationExecutionAttempt(
                execution_id=execution.id,
                attempt_number=attempt_number,
                worker_id=str(worker_id),
                started_at=now,
                lease_expires_at=expires_at,
                status="running",
            )
        )
        nested.commit()
        db.commit()
        log_event(logger, logging.INFO, "attempt_started", execution_id=str(execution.id),
                  automation_id=str(execution.automation_id), execution_status="running",
                  attempt_number=attempt_number,
                  queue_wait_ms=max(0, int((now - execution.created_at).total_seconds() * 1000)))
        return ClaimedExecution(execution.id, automation.id, execution.user_id, attempt_number, worker_id)
    db.rollback()
    return None


def renew_lease(db: Session, claim: ClaimedExecution) -> bool | None:
    """Return None when an action currently holds the row lock; False if ownership is lost."""
    execution = db.scalar(
        select(AutomationExecution)
        .where(AutomationExecution.id == claim.execution_id)
        .with_for_update(skip_locked=True)
    )
    if execution is None:
        db.rollback()
        return None
    now = _db_now(db)
    if (
        execution.status != "running"
        or execution.lease_owner != str(claim.worker_id)
        or execution.attempt_count != claim.attempt_number
        or execution.lease_expires_at is None
        or execution.lease_expires_at <= now
    ):
        db.rollback()
        return False
    attempt = db.scalar(
        select(AutomationExecutionAttempt)
        .where(
            AutomationExecutionAttempt.execution_id == claim.execution_id,
            AutomationExecutionAttempt.attempt_number == claim.attempt_number,
        )
        .with_for_update()
    )
    if attempt is None or attempt.status != "running":
        db.rollback()
        return False
    expires_at = now + timedelta(seconds=settings.worker_lease_seconds)
    execution.heartbeat_at = now
    execution.lease_expires_at = expires_at
    attempt.lease_expires_at = expires_at
    db.commit()
    return True


def _locked_claim_rows(db: Session, claim: ClaimedExecution):
    automation = db.scalar(
        select(Automation)
        .where(Automation.id == claim.automation_id, Automation.user_id == claim.user_id)
        .with_for_update()
    )
    execution = db.scalar(
        select(AutomationExecution)
        .where(AutomationExecution.id == claim.execution_id)
        .with_for_update()
    )
    if automation is None or execution is None:
        return None, None, None
    attempt = db.scalar(
        select(AutomationExecutionAttempt)
        .where(
            AutomationExecutionAttempt.execution_id == claim.execution_id,
            AutomationExecutionAttempt.attempt_number == claim.attempt_number,
        )
        .with_for_update()
    )
    return automation, execution, attempt


def execute_claim(db: Session, claim: ClaimedExecution) -> str | None:
    _set_transaction_limits(db)
    automation, execution, attempt = _locked_claim_rows(db, claim)
    now = _db_now(db)
    if (
        automation is None
        or execution is None
        or attempt is None
        or execution.status != "running"
        or execution.lease_owner != str(claim.worker_id)
        or execution.attempt_count != claim.attempt_number
        or execution.lease_expires_at is None
        or execution.lease_expires_at <= now
        or attempt.status != "running"
    ):
        db.rollback()
        return None
    if not automation.is_enabled:
        _finish_cancelled(db, execution, attempt, now)
        return "cancelled"

    try:
        result_summary = execute_action_snapshot(
            db,
            user_id=execution.user_id,
            automation_id=execution.automation_id,
            snapshot=execution.action_snapshot,
        )
        now = _db_now(db)
        _transition(execution, "succeeded")
        execution.finished_at = now
        execution.lease_owner = None
        execution.lease_expires_at = None
        execution.heartbeat_at = now
        attempt.status = "succeeded"
        attempt.finished_at = now
        attempt.lease_expires_at = None
        attempt.result_summary = result_summary
        if automation.run_sequence == execution.run_sequence:
            _publish_latest_summary(automation, execution, "completed", now)
        _notify_terminal(db, execution, "succeeded")
        db.commit()
        log_event(logger, logging.INFO, "execution_succeeded", execution_id=str(execution.id),
                  automation_id=str(execution.automation_id), execution_status="succeeded",
                  attempt_number=claim.attempt_number,
                  duration_ms=max(0, int((now - attempt.started_at).total_seconds() * 1000)))
        return "succeeded"
    except AutomationActionError:
        db.rollback()
        return _record_failure(claim, ExecutionErrorCategory.UNSUPPORTED_ACTION, retryable=False)
    except (OperationalError, DBAPIError) as exc:
        db.rollback()
        return _record_failure(
            claim,
            ExecutionErrorCategory.EXECUTION_FAILED,
            retryable=_is_retryable_database_error(exc),
        )
    except Exception:
        db.rollback()
        return _record_failure(claim, ExecutionErrorCategory.EXECUTION_FAILED, retryable=False)


def _finish_cancelled(db: Session, execution: AutomationExecution, attempt: AutomationExecutionAttempt, now) -> None:
    payload = safe_error_payload(ExecutionErrorCategory.CANCELLED)
    _transition(execution, "cancelled")
    execution.finished_at = now
    execution.lease_owner = None
    execution.lease_expires_at = None
    execution.heartbeat_at = now
    execution.error_category = payload["error_category"]
    execution.error_summary = payload["error_summary"]
    attempt.status = "failed"
    attempt.finished_at = now
    attempt.lease_expires_at = None
    attempt.error_category = payload["error_category"]
    attempt.error_summary = payload["error_summary"]
    _publish_latest_summary(
        db.get(Automation, execution.automation_id), execution, "cancelled", now
    )
    _notify_terminal(db, execution, "cancelled")
    db.commit()
    log_event(logger, logging.INFO, "execution_cancelled", execution_id=str(execution.id),
              automation_id=str(execution.automation_id), execution_status="cancelled",
              attempt_number=attempt.attempt_number, error_category="cancelled")


def _retry_delay(attempt_number: int) -> float:
    cap = min(
        settings.worker_retry_max_seconds,
        settings.worker_retry_base_seconds * (2 ** max(0, attempt_number - 1)),
    )
    return random.uniform(0.0, cap)


def _record_failure(
    claim: ClaimedExecution, category: ExecutionErrorCategory, *, retryable: bool
) -> str | None:
    db = None
    try:
        db = SessionLocal()
        _set_transaction_limits(db)
        automation, execution, attempt = _locked_claim_rows(db, claim)
        now = _db_now(db)
        if (
            automation is None
            or execution is None
            or attempt is None
            or execution.status != "running"
            or execution.lease_owner != str(claim.worker_id)
            or execution.attempt_count != claim.attempt_number
            or execution.lease_expires_at is None
            or execution.lease_expires_at <= now
            or attempt.status != "running"
        ):
            db.rollback()
            return None
        cancelled = not automation.is_enabled
        payload = safe_error_payload(
            ExecutionErrorCategory.CANCELLED if cancelled else category
        )
        exhausted = execution.attempt_count >= execution.max_attempts
        can_retry = retryable and not exhausted and not cancelled
        attempt.status = "retrying" if can_retry else "failed"
        attempt.finished_at = now
        attempt.lease_expires_at = None
        attempt.error_category = payload["error_category"]
        attempt.error_summary = payload["error_summary"]
        _transition(execution, "cancelled" if cancelled else "retrying" if can_retry else "failed")
        execution.finished_at = None if can_retry else now
        execution.available_at = now + timedelta(seconds=_retry_delay(execution.attempt_count)) if can_retry else execution.available_at
        execution.lease_owner = None
        execution.lease_expires_at = None
        execution.heartbeat_at = now
        execution.error_category = payload["error_category"]
        execution.error_summary = payload["error_summary"]
        if cancelled or not can_retry:
            _publish_latest_summary(
                automation, execution, "cancelled" if cancelled else "failed", now
            )
            _notify_terminal(db, execution, "cancelled" if cancelled else "failed")
        db.commit()
        event = "execution_cancelled" if cancelled else "attempt_retry_scheduled" if can_retry else "execution_failed"
        level = logging.INFO if cancelled or can_retry else logging.WARNING
        log_event(logger, level, event, execution_id=str(execution.id),
                  automation_id=str(execution.automation_id), execution_status=execution.status,
                  attempt_number=claim.attempt_number, error_category=payload["error_category"],
                  retry_in_ms=int((execution.available_at - now).total_seconds() * 1000) if can_retry else None)
        return execution.status
    except Exception:
        if db is not None:
            db.rollback()
    finally:
        if db is not None:
            db.close()


def recover_expired_batch(
    db: Session,
    cursor: RecoveryCursor | None = None,
) -> tuple[int, RecoveryCursor | None]:
    """Recover eligible stale executions from one bounded, nonlocking scan.

    Each candidate is revalidated under locks in Automation -> Execution ->
    Attempt order. A contended candidate is rolled back and skipped so it does
    not prevent other candidates in this scan from being recovered. The cursor
    rotates the bounded scan across the ordered candidate set between sweeps.
    """
    def select_candidates(after: RecoveryCursor | None):
        statement = select(
            AutomationExecution.id,
            AutomationExecution.automation_id,
            AutomationExecution.lease_expires_at,
        ).where(
            AutomationExecution.status == "running",
            AutomationExecution.lease_expires_at < func.clock_timestamp(),
        )
        if after is not None:
            statement = statement.where(
                or_(
                    AutomationExecution.lease_expires_at > after[0],
                    and_(
                        AutomationExecution.lease_expires_at == after[0],
                        AutomationExecution.id > after[1],
                    ),
                )
            )
        return db.execute(
            statement.order_by(
                AutomationExecution.lease_expires_at,
                AutomationExecution.id,
            ).limit(RECOVERY_SCAN_BATCH_SIZE)
        ).all()

    candidates = select_candidates(cursor)
    if not candidates and cursor is not None:
        db.rollback()
        candidates = select_candidates(None)
    if not candidates:
        db.rollback()
        return 0, None

    next_cursor = (candidates[-1].lease_expires_at, candidates[-1].id)
    recovered_count = 0
    for candidate in candidates:
        automation = db.scalar(
            select(Automation)
            .where(Automation.id == candidate.automation_id)
            .execution_options(populate_existing=True)
            .with_for_update(skip_locked=True)
        )
        if automation is None:
            db.rollback()
            continue
        execution = db.scalar(
            select(AutomationExecution)
            .where(AutomationExecution.id == candidate.id)
            .execution_options(populate_existing=True)
            .with_for_update(skip_locked=True)
        )
        now = _db_now(db)
        if (
            execution is None
            or execution.status != "running"
            or execution.lease_expires_at is None
            or execution.lease_expires_at >= now
        ):
            db.rollback()
            continue
        attempt = db.scalar(
            select(AutomationExecutionAttempt)
            .where(
                AutomationExecutionAttempt.execution_id == execution.id,
                AutomationExecutionAttempt.attempt_number == execution.attempt_count,
            )
            .execution_options(populate_existing=True)
            .with_for_update(skip_locked=True)
        )
        if attempt is None or attempt.status != "running":
            db.rollback()
            continue

        payload = safe_error_payload(ExecutionErrorCategory.EXECUTION_FAILED)
        attempt.status = "abandoned"
        attempt.finished_at = now
        attempt.lease_expires_at = None
        attempt.error_category = payload["error_category"]
        attempt.error_summary = payload["error_summary"]
        exhausted = execution.attempt_count >= execution.max_attempts
        if not automation.is_enabled:
            _transition(execution, "cancelled")
            execution.finished_at = now
            cancellation = safe_error_payload(ExecutionErrorCategory.CANCELLED)
            execution.error_category = cancellation["error_category"]
            execution.error_summary = cancellation["error_summary"]
            _publish_latest_summary(automation, execution, "cancelled", now)
        elif exhausted:
            _transition(execution, "failed")
            execution.finished_at = now
            execution.error_category = payload["error_category"]
            execution.error_summary = payload["error_summary"]
            _publish_latest_summary(automation, execution, "failed", now)
        else:
            _transition(execution, "retrying")
            execution.finished_at = None
            execution.available_at = now + timedelta(seconds=_retry_delay(execution.attempt_count))
            execution.error_category = payload["error_category"]
            execution.error_summary = payload["error_summary"]
        execution.lease_owner = None
        execution.lease_expires_at = None
        execution.heartbeat_at = now
        if execution.status in {"failed", "cancelled"}:
            _notify_terminal(db, execution, execution.status)
        db.commit()
        log_event(logger, logging.WARNING, "attempt_abandoned", execution_id=str(execution.id),
                  automation_id=str(execution.automation_id), execution_status=execution.status,
                  attempt_number=execution.attempt_count, error_category=payload["error_category"])
        if execution.status == "failed":
            log_event(logger, logging.WARNING, "execution_failed", execution_id=str(execution.id),
                      automation_id=str(execution.automation_id), execution_status="failed",
                      attempt_number=execution.attempt_count, error_category=payload["error_category"])
        elif execution.status == "cancelled":
            log_event(logger, logging.INFO, "execution_cancelled", execution_id=str(execution.id),
                      automation_id=str(execution.automation_id), execution_status="cancelled",
                      attempt_number=execution.attempt_count, error_category="cancelled")
        elif execution.status == "retrying":
            log_event(logger, logging.INFO, "attempt_retry_scheduled", execution_id=str(execution.id),
                      automation_id=str(execution.automation_id), execution_status="retrying",
                      attempt_number=execution.attempt_count, error_category=payload["error_category"],
                      retry_in_ms=max(0, int((execution.available_at - now).total_seconds() * 1000)))
        recovered_count += 1

    db.rollback()
    return recovered_count, next_cursor
