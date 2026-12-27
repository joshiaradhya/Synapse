"""Transactional durable execution creation, idempotency, and state validation.

Worker claims, leases, action processing, retries, and recovery live in
``automation_worker``; this service owns execution record creation.
"""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models.automation_execution import AutomationExecution
from backend.app.models.workspace_ext import Automation
from backend.app.services.automation_actions import AutomationActionError, build_action_snapshot

DEFAULT_MAX_ATTEMPTS = 3
MAX_AUTOMATION_ATTEMPTS = 10


class ExecutionErrorCategory(StrEnum):
    INVALID_REQUEST = "invalid_request"
    AUTOMATION_UNAVAILABLE = "automation_unavailable"
    AUTOMATION_DISABLED = "automation_disabled"
    UNSUPPORTED_TRIGGER = "unsupported_trigger"
    UNSUPPORTED_ACTION = "unsupported_action"
    EXECUTION_FAILED = "execution_failed"
    CANCELLED = "cancelled"
    INTERNAL_ERROR = "internal_error"


SAFE_ERROR_SUMMARIES = {
    ExecutionErrorCategory.INVALID_REQUEST: "The execution request is invalid.",
    ExecutionErrorCategory.AUTOMATION_UNAVAILABLE: "The automation is unavailable.",
    ExecutionErrorCategory.AUTOMATION_DISABLED: "The automation is disabled.",
    ExecutionErrorCategory.UNSUPPORTED_TRIGGER: "This automation trigger is not available.",
    ExecutionErrorCategory.UNSUPPORTED_ACTION: "This automation action is not available.",
    ExecutionErrorCategory.EXECUTION_FAILED: "The automation execution failed.",
    ExecutionErrorCategory.CANCELLED: "The automation execution was cancelled.",
    ExecutionErrorCategory.INTERNAL_ERROR: "The automation execution could not be completed.",
}


class ExecutionServiceError(ValueError):
    def __init__(self, category: ExecutionErrorCategory):
        self.category = category
        super().__init__(SAFE_ERROR_SUMMARIES[category])


class InvalidExecutionTransition(ExecutionServiceError):
    def __init__(self):
        super().__init__(ExecutionErrorCategory.INVALID_REQUEST)


LEGAL_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"running", "failed", "cancelled"}),
    "running": frozenset({"queued", "retrying", "succeeded", "failed", "cancelled"}),
    "retrying": frozenset({"running", "failed", "cancelled"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}

def validate_max_attempts(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ExecutionServiceError(ExecutionErrorCategory.INVALID_REQUEST)
    if not 1 <= value <= MAX_AUTOMATION_ATTEMPTS:
        raise ExecutionServiceError(ExecutionErrorCategory.INVALID_REQUEST)
    return value


def validate_transition(current_status: str, next_status: str) -> None:
    """Raise unless a transition is allowed by the M2 execution lifecycle."""
    if next_status not in LEGAL_TRANSITIONS.get(current_status, frozenset()):
        raise InvalidExecutionTransition()


def safe_error_payload(category: str | ExecutionErrorCategory, detail: Any = None) -> dict[str, str]:
    """Serialize a known category to fixed text; never persist or expose detail."""
    try:
        safe_category = ExecutionErrorCategory(category)
    except (ValueError, TypeError):
        safe_category = ExecutionErrorCategory.INTERNAL_ERROR
    summary = SAFE_ERROR_SUMMARIES[safe_category][:500]
    return {"error_category": safe_category.value, "error_summary": summary}


def create_automation_execution(
    db: Session,
    *,
    user_id: int,
    automation_id: int,
    idempotency_key: str,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> AutomationExecution:
    execution, _ = get_or_create_automation_execution(
        db,
        user_id=user_id,
        automation_id=automation_id,
        idempotency_key=idempotency_key,
        max_attempts=max_attempts,
    )
    return execution


def get_or_create_automation_execution(
    db: Session,
    *,
    user_id: int,
    automation_id: int,
    idempotency_key: str,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> tuple[AutomationExecution, bool]:
    """Create or return one user-scoped queued execution in the caller's transaction.

    The database unique constraint remains the concurrency boundary. This function
    flushes but does not commit, so callers can include adjacent writes atomically.
    """
    max_attempts = validate_max_attempts(max_attempts)
    if not isinstance(idempotency_key, str):
        raise ExecutionServiceError(ExecutionErrorCategory.INVALID_REQUEST)
    normalized_key = idempotency_key.strip()
    if not normalized_key or len(normalized_key) > 160:
        raise ExecutionServiceError(ExecutionErrorCategory.INVALID_REQUEST)

    automation = db.scalar(
        select(Automation)
        .where(Automation.id == automation_id, Automation.user_id == user_id)
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    if automation is None:
        raise ExecutionServiceError(ExecutionErrorCategory.AUTOMATION_UNAVAILABLE)

    existing = db.scalar(
        select(AutomationExecution).where(
            AutomationExecution.user_id == user_id,
            AutomationExecution.automation_id == automation_id,
            AutomationExecution.idempotency_key == normalized_key,
        )
    )
    if existing is not None:
        return existing, True

    if not automation.is_enabled:
        raise ExecutionServiceError(ExecutionErrorCategory.AUTOMATION_DISABLED)
    if automation.trigger_type != "manual":
        raise ExecutionServiceError(ExecutionErrorCategory.UNSUPPORTED_TRIGGER)

    try:
        action_snapshot = build_action_snapshot(automation)
    except AutomationActionError:
        raise ExecutionServiceError(ExecutionErrorCategory.UNSUPPORTED_ACTION) from None
    now = datetime.now(timezone.utc)
    automation.run_sequence += 1
    execution = AutomationExecution(
        user_id=user_id,
        automation_id=automation.id,
        status="queued",
        trigger_type=automation.trigger_type,
        definition_version=automation.definition_version,
        run_sequence=automation.run_sequence,
        idempotency_key=normalized_key,
        triggered_at=now,
        created_at=now,
        available_at=now,
        max_attempts=max_attempts,
        action_snapshot=action_snapshot,
    )

    try:
        # Savepoint lets a concurrent duplicate lose the unique-key race without
        # invalidating unrelated work in the caller's transaction.
        with db.begin_nested():
            db.add(execution)
            db.flush()
        return execution, False
    except IntegrityError:
        existing = db.scalar(
            select(AutomationExecution).where(
                AutomationExecution.user_id == user_id,
                AutomationExecution.automation_id == automation_id,
                AutomationExecution.idempotency_key == normalized_key,
            )
        )
        if existing is not None:
            automation.run_sequence -= 1
            return existing, True
        raise
