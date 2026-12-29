"""Idempotent, privacy-bounded observations for the Learning Engine."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models.memory import LearningSignal


def record_learning_signal(
    db: Session,
    *,
    user_id: int,
    signal_type: str,
    source_type: str,
    source_ref: str,
    signal_key: str,
    outcome: str,
    weight: float = 1.0,
    explicit: bool = False,
    detail: str | None = None,
) -> bool:
    """Stage a safe signal in the caller's transaction; uniqueness is DB-enforced."""
    if signal_type not in {
        "task_outcome", "automation_outcome", "feedback", "correction",
        "retrieval_relevance", "retrieval_outcome", "context_usefulness", "tool_outcome",
    }:
        raise ValueError("Unsupported learning signal type")
    if outcome not in {"positive", "negative", "neutral"} or not 0 <= weight <= 1:
        raise ValueError("Invalid learning signal outcome")
    if not source_ref or len(source_ref) > 128 or not signal_key or len(signal_key) > 120:
        raise ValueError("Learning signal identifiers are invalid")
    try:
        with db.begin_nested():
            db.add(LearningSignal(
                user_id=user_id,
                signal_type=signal_type,
                source_type=source_type,
                source_ref=source_ref,
                signal_key=signal_key,
                detail=detail,
                outcome=outcome,
                weight=weight,
                explicit=explicit,
            ))
            db.flush()
        return True
    except IntegrityError:
        return False
