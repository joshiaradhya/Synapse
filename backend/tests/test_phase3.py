import pytest
from sqlalchemy.exc import IntegrityError

from backend.app.models import ActivityEvent, Goal, Task, User


def register_and_login(client, email: str) -> str:
    reg = client.post(
        "/auth/register",
        json={"email": email, "password": "SecurePassword123"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/auth/login",
        data={"username": email, "password": "SecurePassword123"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_knowledge_collections_entries_and_on_delete_set_null(client):
    token = register_and_login(client, "know_owner@example.com")
    headers = auth_headers(token)

    col_resp = client.post(
        "/knowledge/collections",
        headers=headers,
        json={"name": "Distributed Systems", "description": "Consensus notes"},
    )
    assert col_resp.status_code == 201
    collection_id = col_resp.json()["id"]

    entry_resp = client.post(
        "/knowledge/entries",
        headers=headers,
        json={
            "title": "Raft Leader Election",
            "topic": "Consensus",
            "collection_id": collection_id,
            "content": "Nodes transition from follower to candidate on timeout.",
            "source_url": "https://raft.github.io/",
            "source_label": "Raft paper",
        },
    )
    assert entry_resp.status_code == 201
    entry_id = entry_resp.json()["id"]

    # Keyword search works
    search = client.get("/knowledge/entries?q=candidate", headers=headers)
    assert search.status_code == 200
    assert [e["id"] for e in search.json()] == [entry_id]

    # Deleting collection preserves entry with collection_id=None (ON DELETE SET NULL)
    del_col = client.delete(f"/knowledge/collections/{collection_id}", headers=headers)
    assert del_col.status_code == 200

    entry_after = client.get(f"/knowledge/entries/{entry_id}", headers=headers)
    assert entry_after.status_code == 200
    assert entry_after.json()["collection_id"] is None


def test_knowledge_cross_user_isolation_and_fk_linking(client):
    token_a = register_and_login(client, "know_a@example.com")
    token_b = register_and_login(client, "know_b@example.com")

    col_a = client.post(
        "/knowledge/collections",
        headers=auth_headers(token_a),
        json={"name": "Private Collection"},
    ).json()["id"]

    # User B cannot link entry to User A's collection
    link_attempt = client.post(
        "/knowledge/entries",
        headers=auth_headers(token_b),
        json={
            "title": "Sneaky Entry",
            "collection_id": col_a,
            "content": "Attempting cross-user FK link.",
        },
    )
    assert link_attempt.status_code == 404

    # User B cannot modify or delete User A's collection
    assert (
        client.patch(
            f"/knowledge/collections/{col_a}",
            headers=auth_headers(token_b),
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/knowledge/collections/{col_a}",
            headers=auth_headers(token_b),
        ).status_code
        == 404
    )

    # Reject unsafe source URL scheme
    bad_url = client.post(
        "/knowledge/entries",
        headers=auth_headers(token_a),
        json={
            "title": "Bad URL Entry",
            "content": "Should reject javascript URLs.",
            "source_url": "javascript:alert(1)",
        },
    )
    assert bad_url.status_code == 422


def test_goals_and_tasks_crud_linking_and_isolation(client):
    token_a = register_and_login(client, "plan_a@example.com")
    token_b = register_and_login(client, "plan_b@example.com")
    headers_a = auth_headers(token_a)
    headers_b = auth_headers(token_b)

    goal_resp = client.post(
        "/goals/",
        headers=headers_a,
        json={
            "title": "Ship Synapse v1",
            "description": "Complete core modules",
            "status": "active",
            "progress": 40,
            "target_date": "2027-01-31",
        },
    )
    assert goal_resp.status_code == 201
    goal_id = goal_resp.json()["id"]

    # Cross-user task linking to User A's goal must fail with 404
    bad_link = client.post(
        "/tasks/",
        headers=headers_b,
        json={"title": "Cross-user task", "goal_id": goal_id},
    )
    assert bad_link.status_code == 404

    task_resp = client.post(
        "/tasks/",
        headers=headers_a,
        json={
            "title": "Write Phase 3 tests",
            "priority": "high",
            "status": "in_progress",
            "goal_id": goal_id,
            "due_date": "2026-12-30",
        },
    )
    assert task_resp.status_code == 201
    task_id = task_resp.json()["id"]

    # Filter by goal and priority
    filtered = client.get(
        f"/tasks/?goal_id={goal_id}&priority=high",
        headers=headers_a,
    )
    assert filtered.status_code == 200
    assert [t["id"] for t in filtered.json()] == [task_id]

    # Mark done
    done_resp = client.patch(
        f"/tasks/{task_id}",
        headers=headers_a,
        json={"status": "done"},
    )
    assert done_resp.status_code == 200
    assert done_resp.json()["status"] == "done"

    # Deleting goal preserves task with goal_id=None
    assert client.delete(f"/goals/{goal_id}", headers=headers_a).status_code == 200
    task_after = client.get(f"/tasks/{task_id}", headers=headers_a)
    assert task_after.status_code == 200
    assert task_after.json()["goal_id"] is None

    # User B cannot see User A's task
    assert client.get(f"/tasks/{task_id}", headers=headers_b).status_code == 404


def test_activity_recorded_same_transaction_and_append_only(client):
    token = register_and_login(client, "act@example.com")
    headers = auth_headers(token)

    mem_id = client.post(
        "/memory/",
        headers=headers,
        json={"title": "Tracked Memory", "content": "Should appear in activity.", "category": "Notes"},
    ).json()["id"]
    client.patch(f"/memory/{mem_id}", headers=headers, json={"is_archived": True})
    client.patch(f"/memory/{mem_id}", headers=headers, json={"is_archived": False})
    client.delete(f"/memory/{mem_id}", headers=headers)

    events = client.get("/activity/?module=memory", headers=headers)
    assert events.status_code == 200
    actions = [e["action"] for e in events.json()]
    assert actions == ["deleted", "restored", "archived", "created"]

    # Append-only: write endpoints do not exist
    assert client.post("/activity/", headers=headers, json={}).status_code == 405
    assert client.delete("/activity/1", headers=headers).status_code == 404


def test_database_check_constraints_enforced(db_session):
    user = User(email="constraints@example.com", password_hash="hashed")
    db_session.add(user)
    db_session.commit()

    # Goal invalid progress
    db_session.add(Goal(user_id=user.id, title="Bad Goal", status="active", progress=150))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Task invalid status
    db_session.add(Task(user_id=user.id, title="Bad Task", status="invalid", priority="low"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Activity invalid module
    db_session.add(
        ActivityEvent(
            user_id=user.id,
            module="unknown",
            action="created",
            entity_type="x",
            entity_id=1,
            summary="Bad event",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_expired_jwt_rejected(client):
    from datetime import datetime, timedelta, timezone
    import jwt
    from backend.app.config import settings

    token = register_and_login(client, "expired@example.com")
    me_ok = client.get("/auth/me", headers=auth_headers(token))
    assert me_ok.status_code == 200
    user_id = me_ok.json()["id"]

    expired_token = jwt.encode(
        {
            "sub": str(user_id),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=5),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    resp = client.get("/auth/me", headers=auth_headers(expired_token))
    assert resp.status_code == 401


def test_activity_isolation_and_failed_op_no_event(client):
    token_a = register_and_login(client, "act_a@example.com")
    token_b = register_and_login(client, "act_b@example.com")
    headers_a = auth_headers(token_a)
    headers_b = auth_headers(token_b)

    # User A creates a goal
    goal_id = client.post(
        "/goals/",
        headers=headers_a,
        json={"title": "Private Goal", "progress": 10},
    ).json()["id"]

    # Failed cross-user task link must NOT create an activity event for either user
    bad_task = client.post(
        "/tasks/",
        headers=headers_b,
        json={"title": "Blocked Task", "goal_id": goal_id},
    )
    assert bad_task.status_code == 404
    assert client.get("/activity/", headers=headers_b).json() == []

    # Invalid payload must NOT create an activity event
    bad_goal = client.post(
        "/goals/",
        headers=headers_a,
        json={"title": "Over Progress", "progress": 101},
    )
    assert bad_goal.status_code == 422

    # User A has exactly 1 event; User B has 0
    events_a = client.get("/activity/", headers=headers_a).json()
    assert len(events_a) == 1
    assert events_a[0]["module"] == "goals"
    assert events_a[0]["action"] == "created"


def test_knowledge_filters_pagination_and_edit(client):
    token = register_and_login(client, "know_filter@example.com")
    headers = auth_headers(token)

    col_id = client.post(
        "/knowledge/collections",
        headers=headers,
        json={"name": "Systems"},
    ).json()["id"]

    patched_col = client.patch(
        f"/knowledge/collections/{col_id}",
        headers=headers,
        json={"name": "Distributed Systems", "description": "Core papers"},
    )
    assert patched_col.status_code == 200
    assert patched_col.json()["name"] == "Distributed Systems"

    e1 = client.post(
        "/knowledge/entries",
        headers=headers,
        json={"title": "Entry One", "topic": "Raft", "collection_id": col_id, "content": "Consensus algorithm"},
    ).json()["id"]
    client.post(
        "/knowledge/entries",
        headers=headers,
        json={"title": "Entry Two", "topic": "Storage", "content": "LSM trees"},
    )

    # Topic filter
    raft = client.get("/knowledge/entries?topic=Raft", headers=headers).json()
    assert [e["id"] for e in raft] == [e1]

    # Collection filter
    in_col = client.get(f"/knowledge/entries?collection_id={col_id}", headers=headers).json()
    assert [e["id"] for e in in_col] == [e1]

    # Empty search
    none = client.get("/knowledge/entries?q=nonexistent_xyz_token", headers=headers).json()
    assert none == []

    # Pagination
    page1 = client.get("/knowledge/entries?skip=0&limit=1", headers=headers).json()
    page2 = client.get("/knowledge/entries?skip=1&limit=1", headers=headers).json()
    assert len(page1) == 1 and len(page2) == 1 and page1[0]["id"] != page2[0]["id"]

    # Edit entry
    edited = client.patch(
        f"/knowledge/entries/{e1}",
        headers=headers,
        json={"title": "Entry One Edited"},
    )
    assert edited.status_code == 200
    assert edited.json()["title"] == "Entry One Edited"


def test_goal_and_task_boundaries_and_cross_user_patch(client):
    token_a = register_and_login(client, "bound_a@example.com")
    token_b = register_and_login(client, "bound_b@example.com")
    headers_a = auth_headers(token_a)
    headers_b = auth_headers(token_b)

    assert client.post("/goals/", headers=headers_a, json={"title": "Bad", "progress": -1}).status_code == 422
    assert client.post("/goals/", headers=headers_a, json={"title": "Bad", "progress": 101}).status_code == 422
    assert client.post("/goals/", headers=headers_a, json={"title": "Bad", "status": "nope"}).status_code == 422

    goal_a = client.post(
        "/goals/",
        headers=headers_a,
        json={"title": "Valid Goal", "status": "active", "progress": 0},
    ).json()["id"]
    goal_b = client.post(
        "/goals/",
        headers=headers_b,
        json={"title": "Other Goal", "status": "paused", "progress": 50},
    ).json()["id"]

    task_a = client.post(
        "/tasks/",
        headers=headers_a,
        json={"title": "Owned Task", "priority": "low", "goal_id": goal_a},
    ).json()["id"]

    # User A cannot PATCH their task to link User B's goal
    hijack_link = client.patch(
        f"/tasks/{task_a}",
        headers=headers_a,
        json={"goal_id": goal_b},
    )
    assert hijack_link.status_code == 404

    # Status filter on goals
    paused_a = client.get("/goals/?status=paused", headers=headers_a).json()
    assert paused_a == []
    active_a = client.get("/goals/?status=active", headers=headers_a).json()
    assert [g["id"] for g in active_a] == [goal_a]
