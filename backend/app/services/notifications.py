from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models.notification import Notification
from backend.app.models.workspace_ext import UserSettings


EVENT_MESSAGES = {
    "task.completed": ("Task completed", "A task was marked complete.", "/tasks-goals"),
    "automation.succeeded": ("Automation completed", "An automation finished successfully.", "/automations/history"),
    "automation.failed": ("Automation failed", "An automation finished with an error.", "/automations/history"),
    "automation.cancelled": ("Automation cancelled", "An automation was cancelled.", "/automations/history"),
}


def create_notification_once(
    db: Session, *, user_id: int, event_key: str, event_type: str
) -> bool:
    """Stage one safe in-app notification atomically with its source event."""
    if event_type not in EVENT_MESSAGES:
        raise ValueError("Unsupported notification event type")
    if not isinstance(event_key, str) or not event_key or len(event_key) > 160:
        raise ValueError("Notification event key must contain 1–160 characters")
    settings_row = db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if settings_row is not None:
        enabled = settings_row.notify_tasks if event_type == "task.completed" else settings_row.notify_automations
        if not enabled:
            return False
    title, summary, target_path = EVENT_MESSAGES[event_type]
    notification = Notification(
        user_id=user_id,
        event_key=event_key,
        event_type=event_type,
        event_version=1,
        title=title,
        summary=summary,
        target_path=target_path,
    )
    try:
        with db.begin_nested():
            db.add(notification)
            db.flush()
        return True
    except IntegrityError:
        # The unique (user_id, event_key) constraint is the cross-request
        # idempotency boundary. The caller retains its outer transaction.
        return False
