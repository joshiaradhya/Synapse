from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.models.login_attempt_bucket import LoginAttemptBucket
from backend.app.routers.auth import router as auth_router
from backend.app.services.login_throttle import login_limit_keys, reserve_login_attempt

pytestmark = pytest.mark.postgres


def _auth_app(factory):
    application = FastAPI()
    application.include_router(auth_router)

    def database_session():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    application.dependency_overrides[get_db] = database_session
    return application


def test_password_login_survives_fastapi_reinitialization_on_postgres(pg_session_factory):
    email = f"{uuid4()}@example.com"
    with TestClient(_auth_app(pg_session_factory)) as first_app:
        registered = first_app.post(
            "/auth/register", json={"email": email, "password": "SecurePassword123"}
        )
        assert registered.status_code == 201

    with TestClient(_auth_app(pg_session_factory)) as restarted_app:
        login = restarted_app.post(
            "/auth/login", data={"username": email, "password": "SecurePassword123"}
        )
        assert login.status_code == 200
        profile = restarted_app.get(
            "/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"}
        )
        assert profile.status_code == 200
        assert profile.json()["email"] == email


def test_postgres_normalized_email_index_rejects_case_and_space_variants(pg_db):
    email = f"{uuid4()}@example.com"
    pg_db.add(User(email=email, password_hash="test-only-hash"))
    pg_db.commit()
    pg_db.add(User(email=f" {email.upper()} ", password_hash="test-only-hash"))
    with pytest.raises(IntegrityError):
        pg_db.commit()
    pg_db.rollback()
    pg_db.add(User(email=f"\t{email.upper()}\t", password_hash="test-only-hash"))
    with pytest.raises(IntegrityError):
        pg_db.commit()
    pg_db.rollback()


def test_postgres_login_throttle_serializes_concurrent_attempt_reservations(pg_session_factory):
    email = f"{uuid4()}@example.com"

    def reserve(_index):
        db = pg_session_factory()
        try:
            reserve_login_attempt(db, email, "127.0.0.1")
            db.commit()
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(reserve, range(24)))

    account_key = login_limit_keys(email, "127.0.0.1")[0][0]
    with pg_session_factory() as db:
        bucket = db.get(LoginAttemptBucket, account_key)
        assert bucket is not None
        assert bucket.failure_count == 24
        assert bucket.blocked_until is not None


def test_postgres_login_throttle_active_lockout_survives_window_expiry(pg_session_factory):
    from datetime import datetime, timedelta, timezone

    email = f"{uuid4()}@example.com"
    start = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        for index in range(4):
            assert reserve_login_attempt(db, email, now=start + timedelta(seconds=index)) is None
        assert reserve_login_attempt(db, email, now=start + timedelta(minutes=10)) is None
        db.commit()

        retry = reserve_login_attempt(db, email, now=start + timedelta(minutes=16))
        assert retry == 540
        db.commit()

        almost = start + timedelta(minutes=25) - timedelta(milliseconds=250)
        assert reserve_login_attempt(db, email, now=almost) == 1
        db.commit()

        assert reserve_login_attempt(db, email, now=start + timedelta(minutes=25)) is None
        db.commit()

        bucket = db.get(LoginAttemptBucket, login_limit_keys(email)[0][0])
        assert bucket is not None
        assert bucket.failure_count == 1
        assert bucket.blocked_until is None
