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


def test_research_crud_sources_links_and_isolation(client):
    ha = auth_headers(register_and_login(client, "res_a@example.com"))
    hb = auth_headers(register_and_login(client, "res_b@example.com"))

    col_a = client.post("/knowledge/collections", headers=ha, json={"name": "AI Papers"}).json()["id"]
    mem_a = client.post(
        "/memory/",
        headers=ha,
        json={"title": "Research Goal", "content": "Track key consensus papers.", "category": "Research"},
    ).json()["id"]

    # Cross-user FK link rejected
    bad = client.post(
        "/research/projects",
        headers=hb,
        json={"title": "Hijacked Link", "knowledge_collection_id": col_a},
    )
    assert bad.status_code == 404

    proj = client.post(
        "/research/projects",
        headers=ha,
        json={
            "title": "Edge Consensus Survey",
            "question": "How do leader leases behave under skew?",
            "knowledge_collection_id": col_a,
            "memory_id": mem_a,
            "progress": 25,
        },
    )
    assert proj.status_code == 201
    pid = proj.json()["id"]

    # Reject unsafe URL
    bad_src = client.post(
        f"/research/projects/{pid}/sources",
        headers=ha,
        json={"title": "Bad", "url": "javascript:alert(1)"},
    )
    assert bad_src.status_code == 422
    for unsafe_url in ("http://example.com", "data:text/html,hi", "file:///etc/passwd", "https://", "https://bad host/"):
        assert client.post(
            f"/research/projects/{pid}/sources",
            headers=ha,
            json={"title": "Invalid URL", "url": unsafe_url},
        ).status_code == 422

    src = client.post(
        f"/research/projects/{pid}/sources",
        headers=ha,
        json={"title": "Raft Thesis", "url": "https://raft.github.io/raft.pdf", "source_type": "paper"},
    )
    assert src.status_code == 201
    sid = src.json()["id"]

    detail = client.get(f"/research/projects/{pid}", headers=ha).json()
    assert len(detail["sources"]) == 1
    assert client.get(f"/research/projects/{pid}", headers=hb).status_code == 404

    assert client.get("/research/projects?q=Consensus", headers=ha).status_code == 200
    assert client.delete(f"/research/projects/{pid}/sources/{sid}", headers=ha).status_code == 200
    assert client.delete(f"/research/projects/{pid}", headers=ha).status_code == 200


def test_learning_paths_lessons_and_isolation(client):
    ha = auth_headers(register_and_login(client, "learn_a@example.com"))
    hb = auth_headers(register_and_login(client, "learn_b@example.com"))

    goal_a = client.post("/goals/", headers=ha, json={"title": "Learn Rust"}).json()["id"]
    entry_a = client.post(
        "/knowledge/entries",
        headers=ha,
        json={"title": "Ownership Basics", "content": "Borrow checker rules."},
    ).json()["id"]

    path = client.post(
        "/learning/paths",
        headers=ha,
        json={"title": "Rust Fundamentals", "topic": "Systems", "goal_id": goal_a},
    )
    assert path.status_code == 201
    path_id = path.json()["id"]

    # User B cannot add lesson to User A's path
    assert (
        client.post(
            f"/learning/paths/{path_id}/lessons",
            headers=hb,
            json={"title": "Unauthorized lesson"},
        ).status_code
        == 404
    )

    lesson = client.post(
        f"/learning/paths/{path_id}/lessons",
        headers=ha,
        json={"title": "Lifetimes", "study_minutes": 45, "knowledge_entry_id": entry_a},
    )
    assert lesson.status_code == 201
    lid = lesson.json()["id"]

    done = client.patch(
        f"/learning/paths/{path_id}/lessons/{lid}",
        headers=ha,
        json={"is_completed": True},
    )
    assert done.status_code == 200 and done.json()["is_completed"] is True

    assert client.delete(f"/learning/paths/{path_id}", headers=ha).status_code == 200


def test_integrations_automations_and_settings_export(client):
    ha = auth_headers(register_and_login(client, "ext_a@example.com"))
    hb = auth_headers(register_and_login(client, "ext_b@example.com"))

    # Integrations catalog honest statuses (never fake connected)
    cats = client.get("/integrations/", headers=ha).json()
    assert len(cats) >= 4
    assert all(i["status"] in ("not_connected", "coming_soon") for i in cats)

    pinned = client.patch(
        "/integrations/arxiv",
        headers=ha,
        json={"is_pinned": True, "notes": "Want paper import"},
    )
    assert pinned.status_code == 200 and pinned.json()["is_pinned"] is True
    assert client.patch("/integrations/unknown_x", headers=ha, json={"is_pinned": True}).status_code == 404

    # Automations declarative action creates task safely
    auto = client.post(
        "/automations/",
        headers=ha,
        json={
            "name": "Weekly Review Task",
            "trigger_type": "manual",
            "action_type": "create_task",
            "action_label": "Run weekly review",
        },
    )
    assert auto.status_code == 201
    aid = auto.json()["id"]
    assert auto.json()["last_status"] == "configured_not_scheduled"

    ran = client.post(f"/automations/{aid}/run", headers=ha)
    assert ran.status_code == 200 and ran.json()["last_status"] == "completed"
    assert any(t["title"] == "Run weekly review" for t in client.get("/tasks/", headers=ha).json())
    assert client.post(f"/automations/{aid}/run", headers=hb).status_code == 404

    planned = client.post("/automations/", headers=ha, json={"name": "Future trigger", "trigger_type": "schedule_planned", "action_type": "record_activity"})
    assert planned.status_code == 201
    assert client.post(f"/automations/{planned.json()['id']}/run", headers=ha).status_code == 409

    # Settings persistence + safe export (never exposes password_hash)
    s_patch = client.patch(
        "/settings/",
        headers=ha,
        json={"display_name": "Aradhya", "appearance": "dark", "memory_auto_context": False},
    )
    assert s_patch.status_code == 200 and s_patch.json()["display_name"] == "Aradhya"

    exported = client.get("/settings/export", headers=ha)
    assert exported.status_code == 200
    assert exported.headers.get("cache-control") == "private, no-store"
    body = exported.json()
    assert body["user"]["email"] == "ext_a@example.com"
    assert "password_hash" not in str(body)
    assert len(body["tasks"]) == 1
    assert client.get("/settings/export", headers=hb).json()["tasks"] == []
