from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from backend.app.models.auth_session import AuthSession
from backend.app.models.notification import Notification
from backend.app.models.user import User
from backend.app.services.auth_sessions import get_active_session, revoke_session
from backend.app.services.notifications import create_notification_once

pytestmark = pytest.mark.postgres


def test_revoked_session_is_rejected_across_independent_postgres_sessions(pg_session_factory):
    with pg_session_factory() as creator:
        user = User(email=f"{uuid4()}@example.com", password_hash="test-only-hash")
        creator.add(user)
        creator.flush()
        session = AuthSession(
            id=uuid4().hex * 2,
            user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
        creator.add(session)
        creator.commit()
        user_id, session_id = user.id, session.id

    first = pg_session_factory()
    second = pg_session_factory()
    try:
        assert get_active_session(first, user_id=user_id, session_id=session_id) is not None
        revoked = second.scalar(select(AuthSession).where(AuthSession.id == session_id).with_for_update())
        assert revoke_session(second, revoked, event_type="revoked_by_user")
        second.commit()
        first.expire_all()
        assert get_active_session(first, user_id=user_id, session_id=session_id) is None
    finally:
        first.close()
        second.close()


def test_concurrent_notification_event_key_has_one_postgres_winner(pg_session_factory):
    with pg_session_factory() as db:
        user = User(email=f"{uuid4()}@example.com", password_hash="test-only-hash")
        db.add(user)
        db.commit()
        user_id = user.id

    def create_one(_index: int) -> bool:
        db = pg_session_factory()
        try:
            created = create_notification_once(
                db,
                user_id=user_id,
                event_key="automation-execution:9001:succeeded",
                event_type="automation.succeeded",
            )
            db.commit()
            return created
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(create_one, range(16)))

    with pg_session_factory() as db:
        count = db.scalar(select(func.count()).select_from(Notification).where(
            Notification.user_id == user_id,
            Notification.event_key == "automation-execution:9001:succeeded",
        ))
    assert sum(results) == 1
    assert count == 1
