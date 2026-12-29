from datetime import datetime, timedelta, timezone
import secrets

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.models.auth_session import AuthSession, AuthSessionEvent


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_auth_session(db: Session, user_id: int) -> tuple[AuthSession, str]:
    """Create a persisted session and signed access token in the caller transaction."""
    now = utc_now()
    session = AuthSession(
        id=secrets.token_urlsafe(32),
        user_id=user_id,
        created_at=now,
        expires_at=now + timedelta(minutes=settings.access_token_expire_minutes),
    )
    db.add(session)
    db.flush()
    db.add(AuthSessionEvent(user_id=user_id, session_id=session.id, event_type="created"))
    token = jwt.encode(
        {"sub": str(user_id), "sid": session.id, "exp": session.expires_at},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return session, token


def get_active_session(db: Session, *, user_id: int, session_id: str) -> AuthSession | None:
    return db.scalar(
        select(AuthSession).where(
            AuthSession.id == session_id,
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > utc_now(),
        )
    )


def revoke_session(db: Session, session: AuthSession, *, event_type: str = "revoked") -> bool:
    if session.revoked_at is not None:
        return False
    session.revoked_at = utc_now()
    db.add(AuthSessionEvent(user_id=session.user_id, session_id=session.id, event_type=event_type))
    return True
