from backend.app.config import settings
import jwt

from datetime import datetime, timedelta, timezone

from pwdlib import PasswordHash
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.services.auth_sessions import get_active_session


# Password hashing
password_hash = PasswordHash.recommended()


# OAuth2 authentication scheme
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)


# Create JWT access token
def create_access_token(user_id: int) -> str:
    secret_key = settings.jwt_secret_key
    algorithm = settings.jwt_algorithm
    expires_minutes = settings.access_token_expire_minutes

    if expires_minutes <= 0:
        raise RuntimeError("Token expiration must be positive")

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes
    )

    payload = {
        "sub": str(user_id),
        "exp": expire
    }

    return jwt.encode(
        payload,
        secret_key,
        algorithm=algorithm
    )


# Get currently authenticated user
def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:

    secret_key = settings.jwt_secret_key
    algorithm = settings.jwt_algorithm

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[algorithm]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise credentials_exception

        user_id = int(user_id)

    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise credentials_exception

    session_id = payload.get("sid")
    if session_id is not None:
        if not isinstance(session_id, str) or get_active_session(db, user_id=user_id, session_id=session_id) is None:
            raise credentials_exception

    user = db.get(User, user_id)

    if user is None:
        raise credentials_exception

    return user


def current_session_id(token: str) -> str | None:
    """Read the optional session claim from an already-authenticated JWT."""
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.InvalidTokenError:
        return None
    value = payload.get("sid")
    return value if isinstance(value, str) else None


# Hash password
def hash_password(password: str) -> str:
    return password_hash.hash(password)


# Verify password
def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    return password_hash.verify(
        plain_password,
        hashed_password
    )
