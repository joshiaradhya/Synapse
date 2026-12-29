from backend.app.models.notification import Notification
from backend.app.models.workspace_ext import UserSettings


def register_login(client, email: str):
    created = client.post(
        "/auth/register", json={"email": email, "password": "SecurePassword123"}
    )
    assert created.status_code == 201
    logged_in = client.post(
        "/auth/login", data={"username": email, "password": "SecurePassword123"}
    )
    assert logged_in.status_code == 200
    return logged_in.json()["access_token"]


def auth(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_session_is_persisted_listed_and_revocation_invalidates_token(client, db_session):
    first_token = register_login(client, "sessions@example.com")
    first = client.get("/auth/sessions", headers=auth(first_token))
    assert first.status_code == 200
    assert len(first.json()["items"]) == 1
    first_session = first.json()["items"][0]
    assert first_session["current"] is True

    second_token = client.post(
        "/auth/login", data={"username": "sessions@example.com", "password": "SecurePassword123"}
    ).json()["access_token"]
    sessions = client.get("/auth/sessions", headers=auth(second_token)).json()["items"]
    assert len(sessions) == 2
    assert sum(session["current"] for session in sessions) == 1

    response = client.delete(f"/auth/sessions/{first_session['id']}", headers=auth(second_token))
    assert response.status_code == 200
    assert response.json() == {"revoked": True}
    assert client.get("/auth/me", headers=auth(first_token)).status_code == 401
    assert client.get("/auth/me", headers=auth(second_token)).status_code == 200

    from backend.app.models.auth_session import AuthSessionEvent
    events = db_session.query(AuthSessionEvent).filter_by(user_id=1).all()
    assert {event.event_type for event in events} == {"created", "revoked_by_user"}


def test_logout_revokes_current_session(client):
    token = register_login(client, "logout-session@example.com")
    assert client.post("/auth/logout", headers=auth(token)).json() == {
        "authenticated": False,
        "revocation_confirmed": True,
    }
    assert client.get("/auth/me", headers=auth(token)).status_code == 401


def test_session_inventory_and_revocation_are_user_scoped(client):
    token_a = register_login(client, "session-owner-a@example.com")
    token_b = register_login(client, "session-owner-b@example.com")
    own_session = client.get("/auth/sessions", headers=auth(token_a)).json()["items"][0]
    assert client.delete(f"/auth/sessions/{own_session['id']}", headers=auth(token_b)).status_code == 404
    assert len(client.get("/auth/sessions", headers=auth(token_b)).json()["items"]) == 1


def test_revoke_others_keeps_current_session_active(client):
    first_token = register_login(client, "session-revoke-others@example.com")
    second_token = client.post(
        "/auth/login", data={"username": "session-revoke-others@example.com", "password": "SecurePassword123"}
    ).json()["access_token"]
    result = client.post("/auth/sessions/revoke-others", headers=auth(second_token))
    assert result.status_code == 200 and result.json() == {"revoked_count": 1}
    assert client.get("/auth/me", headers=auth(first_token)).status_code == 401
    assert client.get("/auth/me", headers=auth(second_token)).status_code == 200


def test_session_record_survives_api_reinitialization(client, db_session):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.app.database import get_db
    from backend.app.routers.auth import router as auth_router

    token = register_login(client, "session-restart@example.com")
    restarted_app = FastAPI()
    restarted_app.include_router(auth_router)

    def override_db():
        yield db_session

    restarted_app.dependency_overrides[get_db] = override_db
    with TestClient(restarted_app) as restarted_client:
        response = restarted_client.get("/auth/me", headers=auth(token))
        assert response.status_code == 200
        assert response.json()["email"] == "session-restart@example.com"


def test_expired_session_record_rejects_still_signed_token(client, db_session):
    from datetime import datetime, timedelta, timezone
    import jwt
    from backend.app.config import settings
    from backend.app.models.auth_session import AuthSession

    token = register_login(client, "session-expiry@example.com")
    claims = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    session = db_session.get(AuthSession, claims["sid"])
    session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    assert client.get("/auth/me", headers=auth(token)).status_code == 401


def test_pre_session_jwt_remains_usable_until_signed_expiry(client):
    from backend.app.security import create_access_token
    from backend.app.models.user import User

    created = client.post("/auth/register", json={
        "email": "legacy-jwt@example.com", "password": "SecurePassword123"
    })
    assert created.status_code == 201
    token = create_access_token(created.json()["id"])
    assert client.get("/auth/me", headers=auth(token)).status_code == 200


def test_logout_reports_legacy_token_revocation_as_unconfirmed(client):
    from backend.app.security import create_access_token

    created = client.post("/auth/register", json={
        "email": "legacy-logout@example.com", "password": "SecurePassword123"
    })
    assert created.status_code == 201
    token = create_access_token(created.json()["id"])

    response = client.post("/auth/logout", headers=auth(token))
    assert response.status_code == 200
    assert response.json() == {
        "authenticated": False,
        "revocation_confirmed": False,
    }
    # Legacy JWT compatibility remains until the token's original expiry.
    assert client.get("/auth/me", headers=auth(token)).status_code == 200


def test_task_completion_creates_preference_controlled_notification(client, db_session):
    token = register_login(client, "notification-task@example.com")
    headers = auth(token)
    task = client.post("/tasks/", headers=headers, json={"title": "Finish report"}).json()
    completed = client.patch(f"/tasks/{task['id']}", headers=headers, json={"status": "done"})
    assert completed.status_code == 200
    inbox = client.get("/notifications/", headers=headers)
    assert inbox.status_code == 200
    assert inbox.json()["unread_count"] == 1
    item = inbox.json()["items"][0]
    assert item["event_type"] == "task.completed"
    assert item["summary"] == "A task was marked complete."

    marked = client.patch(f"/notifications/{item['id']}/read", headers=headers)
    assert marked.status_code == 200 and marked.json()["read_at"] is not None
    assert client.get("/notifications/", headers=headers).json()["unread_count"] == 0


def test_notifications_are_isolated_and_read_all_is_idempotent(client, db_session):
    owner_token = register_login(client, "notification-owner@example.com")
    other_token = register_login(client, "notification-other@example.com")
    owner_headers = auth(owner_token)
    task = client.post("/tasks/", headers=owner_headers, json={"title": "Close notes"}).json()
    client.patch(f"/tasks/{task['id']}", headers=owner_headers, json={"status": "done"})
    item = client.get("/notifications/", headers=owner_headers).json()["items"][0]

    assert client.get("/notifications/", headers=auth(other_token)).json() == {"items": [], "unread_count": 0}
    assert client.patch(f"/notifications/{item['id']}/read", headers=auth(other_token)).status_code == 404
    assert client.post("/notifications/read-all", headers=owner_headers).json() == {"updated_count": 1}
    assert client.post("/notifications/read-all", headers=owner_headers).json() == {"updated_count": 0}


def test_task_notification_preference_and_event_idempotency(db_session):
    from backend.app.models.user import User
    from backend.app.services.notifications import create_notification_once

    user = User(email="notify-pref@example.com", password_hash="test")
    db_session.add(user)
    db_session.flush()
    db_session.add(UserSettings(user_id=user.id, notify_tasks=False))
    db_session.flush()
    assert not create_notification_once(
        db_session, user_id=user.id, event_key="task:1:done:1", event_type="task.completed"
    )
    db_session.query(UserSettings).filter_by(user_id=user.id).update({"notify_tasks": True})
    db_session.flush()
    assert create_notification_once(
        db_session, user_id=user.id, event_key="task:1:done:1", event_type="task.completed"
    )
    assert not create_notification_once(
        db_session, user_id=user.id, event_key="task:1:done:1", event_type="task.completed"
    )
    assert db_session.query(Notification).filter_by(user_id=user.id).count() == 1


def test_notification_failure_rolls_back_task_completion(client, db_session, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    import backend.app.routers.tasks as task_router
    from backend.app.models.activity import ActivityEvent
    from backend.app.models.planning import Task

    token = register_login(client, "notification-rollback@example.com")
    headers = auth(token)
    task = client.post("/tasks/", headers=headers, json={"title": "Do not partially complete"}).json()

    def fail_notification(*_args, **_kwargs):
        raise SQLAlchemyError("injected notification failure")

    monkeypatch.setattr(task_router, "create_notification_once", fail_notification)
    response = client.patch(f"/tasks/{task['id']}", headers=headers, json={"status": "done"})
    assert response.status_code == 500
    db_session.expire_all()
    assert db_session.get(Task, task["id"]).status == "todo"
    assert db_session.query(ActivityEvent).filter_by(entity_id=task["id"], action="completed").count() == 0


def test_synchronous_automation_run_creates_durable_status_notification(client):
    token = register_login(client, "notification-automation@example.com")
    headers = auth(token)
    automation = client.post("/automations/", headers=headers, json={
        "name": "Record a run", "action_type": "record_activity", "trigger_type": "manual",
    })
    assert automation.status_code == 201
    run = client.post(f"/automations/{automation.json()['id']}/run", headers=headers)
    assert run.status_code == 200
    inbox = client.get("/notifications/", headers=headers).json()
    assert inbox["unread_count"] == 1
    assert inbox["items"][0]["event_type"] == "automation.succeeded"


def test_automation_notification_preference_suppresses_only_notification(client):
    token = register_login(client, "notification-pref@example.com")
    headers = auth(token)
    assert client.patch("/settings/", headers=headers, json={"notify_automations": False}).status_code == 200
    automation = client.post("/automations/", headers=headers, json={
        "name": "Run without inbox item", "action_type": "record_activity", "trigger_type": "manual",
    }).json()
    assert client.post(f"/automations/{automation['id']}/run", headers=headers).status_code == 200
    assert client.get("/notifications/", headers=headers).json()["unread_count"] == 0
