from backend.app.schemas.studio import MAX_CANVAS_BYTES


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


def test_studio_workspace_crud_duplicate_and_activity(client):
    token = register_and_login(client, "studio_owner@example.com")
    headers = auth_headers(token)

    created = client.post(
        "/studio/workspaces",
        headers=headers,
        json={
            "name": "System Architecture",
            "description": "Core API topology",
            "template": "architecture",
            "canvas_data": {
                "nodes": [{"id": "n1", "type": "process", "position": {"x": 0, "y": 0}, "data": {"label": "API"}}],
                "edges": [],
                "viewport": {"x": 0, "y": 0, "zoom": 1},
            },
        },
    )
    assert created.status_code == 201
    ws = created.json()
    ws_id = ws["id"]
    assert ws["version"] == 1
    assert ws["template"] == "architecture"

    # List returns summaries without canvas_data blob
    listed = client.get("/studio/workspaces", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert "canvas_data" not in listed.json()[0]

    # Rename
    renamed = client.patch(
        f"/studio/workspaces/{ws_id}",
        headers=headers,
        json={"name": "Synapse Architecture v2"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Synapse Architecture v2"

    # Duplicate
    dup = client.post(f"/studio/workspaces/{ws_id}/duplicate", headers=headers)
    assert dup.status_code == 201
    assert dup.json()["name"] == "Synapse Architecture v2 (Copy)"
    assert dup.json()["version"] == 1
    assert len(dup.json()["canvas_data"]["nodes"]) == 1

    # Delete original
    deleted = client.delete(f"/studio/workspaces/{ws_id}", headers=headers)
    assert deleted.status_code == 200
    assert client.get(f"/studio/workspaces/{ws_id}", headers=headers).status_code == 404

    # Studio activity recorded cleanly
    events = client.get("/activity/?module=studio", headers=headers).json()
    actions = [e["action"] for e in events]
    assert "created" in actions and "updated" in actions and "deleted" in actions


def test_studio_optimistic_concurrency_and_isolation(client):
    token_a = register_and_login(client, "studio_a@example.com")
    token_b = register_and_login(client, "studio_b@example.com")
    ha = auth_headers(token_a)
    hb = auth_headers(token_b)

    ws_id = client.post(
        "/studio/workspaces",
        headers=ha,
        json={"name": "Private Board", "template": "blank"},
    ).json()["id"]

    # First save increments version 1 -> 2
    save1 = client.put(
        f"/studio/workspaces/{ws_id}/document",
        headers=ha,
        json={
            "expected_version": 1,
            "canvas_data": {
                "nodes": [{"id": "a", "type": "sticky", "position": {"x": 40, "y": 40}, "data": {"label": "Idea"}}],
                "edges": [],
                "viewport": {"x": 10, "y": 20, "zoom": 1.2},
            },
        },
    )
    assert save1.status_code == 200
    assert save1.json()["version"] == 2

    # Stale save with expected_version=1 MUST return 409 Conflict
    stale = client.put(
        f"/studio/workspaces/{ws_id}/document",
        headers=ha,
        json={"expected_version": 1, "canvas_data": {"nodes": [], "edges": []}},
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["current_version"] == 2

    # Cross-user access strictly blocked
    assert client.get(f"/studio/workspaces/{ws_id}", headers=hb).status_code == 404
    assert client.patch(f"/studio/workspaces/{ws_id}", headers=hb, json={"name": "X"}).status_code == 404
    assert client.put(
        f"/studio/workspaces/{ws_id}/document",
        headers=hb,
        json={"expected_version": 2, "canvas_data": {"nodes": [], "edges": []}},
    ).status_code == 404
    assert client.post(f"/studio/workspaces/{ws_id}/duplicate", headers=hb).status_code == 404
    assert client.delete(f"/studio/workspaces/{ws_id}", headers=hb).status_code == 404


def test_studio_validation_and_size_limit(client):
    token = register_and_login(client, "studio_val@example.com")
    headers = auth_headers(token)

    ws_id = client.post(
        "/studio/workspaces",
        headers=headers,
        json={"name": "Validation Board"},
    ).json()["id"]

    # Missing node position
    bad_node = client.put(
        f"/studio/workspaces/{ws_id}/document",
        headers=headers,
        json={"expected_version": 1, "canvas_data": {"nodes": [{"id": "n1"}], "edges": []}},
    )
    assert bad_node.status_code == 422

    # Oversized document > 2 MiB rejected
    huge_text = "x" * (MAX_CANVAS_BYTES + 1024)
    huge = client.put(
        f"/studio/workspaces/{ws_id}/document",
        headers=headers,
        json={
            "expected_version": 1,
            "canvas_data": {
                "nodes": [{"id": "big", "position": {"x": 0, "y": 0}, "data": {"label": huge_text}}],
                "edges": [],
            },
        },
    )
    assert huge.status_code == 422
