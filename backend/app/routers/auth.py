import secrets
import hmac
from functools import lru_cache

import jwt
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from fastapi.security import OAuth2PasswordRequestForm

from sqlalchemy.orm import Session
from pydantic import EmailStr, TypeAdapter, ValidationError

from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.schemas.user import (
    UserCreate,
    UserResponse,
    TokenResponse
)
from backend.app.security import (
    hash_password,
    verify_password,
    get_current_user
)
from backend.app.config import settings
from backend.app.schemas.user import GoogleTokenRequest
from backend.app.schemas.user import AuthSessionListResponse, AuthSessionResponse
from backend.app.models.auth_session import AuthSession
from backend.app.services.auth_sessions import create_auth_session, revoke_session, utc_now
from backend.app.security import current_session_id
from backend.app.services.email_identity import ASCII_EDGE_WHITESPACE, normalize_email
from backend.app.services.login_throttle import (
    clear_login_failures,
    prune_expired_login_buckets,
    reserve_login_attempt,
    trusted_network_identity,
)
from backend.app.services.ai_gateway import provision_initial_user_key


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def _normalize_email(email: str) -> str:
    return normalize_email(email)


@lru_cache(maxsize=1)
def _dummy_password_hash() -> str:
    """Use an Argon2 hash for unknown accounts to reduce login timing leaks."""
    return hash_password(secrets.token_urlsafe(32))


# REGISTER — Create a new user
@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register_user(
    user_data: UserCreate,
    response: Response,
    db: Session = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    normalized_email = _normalize_email(str(user_data.email))

    # Check whether email already exists
    existing_user = db.scalar(select(User).where(
        func.lower(func.btrim(User.email, ASCII_EDGE_WHITESPACE)) == normalized_email
    ))

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    # Hash password
    hashed_password = hash_password(user_data.password)

    # Create user
    new_user = User(
        email=normalized_email,
        password_hash=hashed_password
    )

    try:
        db.add(new_user)
        db.flush()
        initial_api_key = provision_initial_user_key(db, new_user.id)
        db.commit()
        db.refresh(new_user)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database operation failed"
        )

    except Exception:
        db.rollback()
        raise

    return {"id": new_user.id, "email": new_user.email, "initial_api_key": initial_api_key}


# LOGIN — Authenticate user and issue JWT
@router.post(
    "/login",
    response_model=TokenResponse
)
def login_user(
    request: Request,
    response: Response,
    user_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    raw_email = user_data.username
    try:
        normalized_email = _normalize_email(raw_email)
    except ValueError:
        normalized_email = raw_email[:512].strip(ASCII_EDGE_WHITESPACE).lower()
    source_peer = trusted_network_identity(
        request.client.host if request.client else None,
        request.headers.get("x-forwarded-for"),
        settings.trusted_proxy_cidrs,
    )

    prune_expired_login_buckets(db)
    retry_after = reserve_login_attempt(db, normalized_email, source_peer)
    db.commit()
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )

    user = None
    if normalized_email:
        user = db.scalar(select(User).where(
            func.lower(func.btrim(User.email, ASCII_EDGE_WHITESPACE)) == normalized_email
        ))

    password_hash_value = user.password_hash if user else _dummy_password_hash()
    password_valid = (
        len(user_data.password) <= 128
        and verify_password(user_data.password, password_hash_value)
    )
    if not user or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    clear_login_failures(db, normalized_email, source_peer)
    _session, access_token = create_auth_session(db, user.id)
    db.commit()

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


def _verify_google_id_token(id_token: str, expected_nonce: str) -> dict:
    """Verify a Google-signed OIDC ID token and its request-bound nonce."""
    if not settings.google_client_id:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured")
    try:
        signing_key = jwt.PyJWKClient(
            "https://www.googleapis.com/oauth2/v3/certs", timeout=5
        ).get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.google_client_id,
            options={"require": ["exp", "iat", "iss", "sub", "aud", "email", "email_verified", "nonce"]},
        )
    except (jwt.PyJWTError, OSError, TimeoutError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified") from exc

    if claims.get("iss") not in {"https://accounts.google.com", "accounts.google.com"}:
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified")
    if claims.get("azp") not in (None, settings.google_client_id):
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified")
    if isinstance(claims.get("aud"), list) and len(claims["aud"]) > 1 and claims.get("azp") != settings.google_client_id:
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified")
    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not hmac.compare_digest(nonce, expected_nonce):
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified")
    if claims.get("email_verified") is not True:
        raise HTTPException(status_code=403, detail="A verified Google email address is required")
    if (not isinstance(claims.get("sub"), str) or not 1 <= len(claims["sub"]) <= 255
        or not isinstance(claims.get("email"), str)):
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified")
    try:
        claims["email"] = str(TypeAdapter(EmailStr).validate_python(claims["email"]))
    except ValidationError as exc:
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified") from exc
    return claims


@router.post("/google", response_model=TokenResponse)
def login_with_google(
    google_data: GoogleTokenRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Accept only a server-verified Google OIDC identity and issue a Synapse JWT."""
    response.headers["Cache-Control"] = "no-store"
    claims = _verify_google_id_token(google_data.id_token, google_data.nonce)
    normalized_email = _normalize_email(claims["email"])
    google_sub = claims["sub"]

    try:
        user = db.scalar(select(User).where(User.google_sub == google_sub).with_for_update())
        if user is None:
            user = db.scalar(select(User).where(
                func.lower(func.btrim(User.email, ASCII_EDGE_WHITESPACE)) == normalized_email
            ).with_for_update())
            if user is not None:
                if user.google_sub and user.google_sub != google_sub:
                    raise HTTPException(status_code=409, detail="This email is linked to a different Google account")
                user.google_sub = google_sub
            else:
                # OAuth-only accounts retain the existing non-null password-hash invariant.
                # The random password is never returned or retained in plaintext.
                user = User(
                    email=normalized_email,
                    password_hash=hash_password(secrets.token_urlsafe(48)),
                    google_sub=google_sub,
                )
                db.add(user)
                db.flush()
                provision_initial_user_key(db, user.id)
        _session, access_token = create_auth_session(db, user.id)
        db.commit()
        db.refresh(user)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="This Google account could not be linked safely") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Authentication could not be completed") from exc

    return {"access_token": access_token, "token_type": "bearer"}


# ME — Retrieve currently authenticated user profile
@router.get(
    "/me",
    response_model=UserResponse
)
def read_current_user(
    current_user: User = Depends(get_current_user)
):
    return current_user


@router.get("/sessions", response_model=AuthSessionListResponse)
def list_current_user_sessions(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    current_id = current_session_id(token)
    sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == current_user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > utc_now(),
        ).order_by(AuthSession.created_at.desc(), AuthSession.id.desc()).limit(50)
    ).all()
    return {"items": [
        AuthSessionResponse(
            id=item.id, created_at=item.created_at, expires_at=item.expires_at,
            current=item.id == current_id,
        ) for item in sessions
    ]}


@router.delete("/sessions/{session_id}", status_code=status.HTTP_200_OK)
def revoke_user_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session = db.scalar(select(AuthSession).where(
        AuthSession.id == session_id, AuthSession.user_id == current_user.id
    ).with_for_update())
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    revoke_session(db, session, event_type="revoked_by_user")
    db.commit()
    return {"revoked": True}


@router.post("/sessions/revoke-others", status_code=status.HTTP_200_OK)
def revoke_other_user_sessions(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    current_id = current_session_id(token)
    if current_id is None:
        raise HTTPException(status_code=409, detail="Sign in again to manage sessions")
    sessions = db.scalars(select(AuthSession).where(
        AuthSession.user_id == current_user.id,
        AuthSession.id != current_id,
        AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > utc_now(),
    ).with_for_update()).all()
    for session in sessions:
        revoke_session(db, session, event_type="revoked_by_user")
    db.commit()
    return {"revoked_count": len(sessions)}


@router.post("/logout", status_code=status.HTTP_200_OK)
def revoke_current_session(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session_id = current_session_id(token)
    revocation_confirmed = session_id is not None
    if session_id is not None:
        session = db.scalar(select(AuthSession).where(
            AuthSession.id == session_id, AuthSession.user_id == current_user.id
        ).with_for_update())
        if session is not None:
            revoke_session(db, session)
            db.commit()
        else:
            # A session-bearing token that authenticated successfully should
            # resolve to a persisted row. Treat a missing row as unconfirmed.
            revocation_confirmed = False
    return {"authenticated": False, "revocation_confirmed": revocation_confirmed}
