from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app.models.profile import UserProfile
from backend.app.models.user import User
from backend.app.routers.auth import router as auth_router
from backend.app.routers.profile import router as profile_router
from backend.app.routers.workspace_ext import settings_router

pytestmark = pytest.mark.postgres


def _app(factory):
    application = FastAPI()
    application.include_router(auth_router)
    application.include_router(profile_router)
    application.include_router(settings_router)

    def database_session():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    application.dependency_overrides[get_db] = database_session
    return application


def _create_login(client, email: str) -> dict[str, str]:
    assert client.post("/auth/register", json={
        "email": email, "password": "SecurePassword123",
    }).status_code == 201
    response = client.post("/auth/login", data={
        "username": email, "password": "SecurePassword123",
    })
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_postgres_profile_settings_persist_and_remain_account_scoped(pg_session_factory):
    one_email = f"profile-{uuid4()}@example.com"
    two_email = f"profile-{uuid4()}@example.com"
    with TestClient(_app(pg_session_factory)) as client:
        one_headers = _create_login(client, one_email)
        two_headers = _create_login(client, two_email)
        update = client.patch("/profile/", headers=one_headers, json={
            "display_name": "Postgres User", "username": f"user_{uuid4().hex[:12]}",
            "timezone": "Europe/London", "date_format": "dmy", "time_format": "12h",
        })
        assert update.status_code == 200
        profile = client.get("/profile/", headers=one_headers).json()
        assert profile["display_name"] == "Postgres User"
        assert profile["timezone"] == "Europe/London"
        assert profile["date_format"] == "dmy"
        assert profile["time_format"] == "12h"

        changed = client.patch("/settings/", headers=one_headers, json={
            "appearance": "system", "accent_color": "teal", "default_landing_page": "research",
        })
        assert changed.status_code == 200
        assert client.get("/settings/", headers=one_headers).json()["accent_color"] == "teal"

        other = client.get("/profile/", headers=two_headers).json()
        assert other["display_name"] is None
        assert other["timezone"] == "UTC"
        assert client.get("/settings/", headers=two_headers).json()["default_landing_page"] == "home"


def test_postgres_profile_username_unique_constraint_is_database_enforced(pg_session_factory):
    with pg_session_factory() as db:
        first = User(email=f"profile-unique-{uuid4()}@example.com", password_hash="test-only-hash")
        second = User(email=f"profile-unique-{uuid4()}@example.com", password_hash="test-only-hash")
        db.add_all([first, second])
        db.flush()
        db.add_all([
            UserProfile(user_id=first.id, username="unique_profile_name"),
            UserProfile(user_id=second.id, username="unique_profile_name"),
        ])
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
