from sqlalchemy.orm import Session

from backend.app.models.activity import ActivityEvent


def record_activity(
    db: Session,
    *,
    user_id: int,
    module: str,
    action: str,
    entity_type: str,
    entity_id: int | None,
    summary: str,
) -> ActivityEvent:
    """
    Stage an activity event inside the caller's active database transaction.

    Callers MUST commit (or roll back) together with the entity mutation.
    For deletions, call this BEFORE deleting the entity.
    """
    truncated_summary = summary[:200]
    event = ActivityEvent(
        user_id=user_id,
        module=module,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=truncated_summary,
    )
    db.add(event)
    return event
