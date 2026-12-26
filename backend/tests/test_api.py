from fastapi.testclient import TestClient
from backend.app.main import app

def register_and_login(client, email):
    client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "SecurePassword123"
        }
    )

    response = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": "SecurePassword123"
        }
    )

    return response.json()["access_token"]

def test_memory_requires_authentication(client):
    response = client.get("/memory/")

    assert response.status_code == 401

def test_invalid_token(client):
    response = client.get(
        "/memory/",
        headers={
            "Authorization": "Bearer invalid-token"
        }
    )

    assert response.status_code == 401

def test_health_check(client):
    response = client.get("/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "healthy",
        "service": "synapse-api"
    }


def test_user_registration(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "test@example.com",
            "password": "SecurePassword123"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == "test@example.com"
    assert "id" in data
    assert "password_hash" not in data


def test_duplicate_registration(client):
    user_data = {
        "email": "duplicate@example.com",
        "password": "SecurePassword123"
    }

    first_response = client.post(
        "/auth/register",
        json=user_data
    )

    second_response = client.post(
        "/auth/register",
        json=user_data
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_user_login(client):
    # First, register a user
    client.post(
        "/auth/register",
        json={
            "email": "login@example.com",
            "password": "SecurePassword123"
        }
    )

    # Then, log in using OAuth2 form data
    response = client.post(
        "/auth/login",
        data={
            "username": "login@example.com",
            "password": "SecurePassword123"
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"

def test_authenticated_memory_creation(client):
    token = register_and_login(
        client,
        "memory@example.com"
    )

    response = client.post(
        "/memory/",
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={
            "title": "Learning FastAPI",
            "content": "I learned JWT authentication today.",
            "category": "Learning"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Learning FastAPI"
    assert data["category"] == "Learning"
    assert "id" in data


def test_user_memory_isolation(client):
    # Create two separate users and obtain their tokens
    token_a = register_and_login(
        client,
        "user_a@example.com"
    )

    token_b = register_and_login(
        client,
        "user_b@example.com"
    )

    # User A creates a memory
    create_response = client.post(
        "/memory/",
        headers={
            "Authorization": f"Bearer {token_a}"
        },
        json={
            "title": "Private Research",
            "content": "This belongs exclusively to User A.",
            "category": "Research"
        }
    )

    assert create_response.status_code == 201

    memory_id = create_response.json()["id"]

    # User B retrieves their memories
    user_b_memories = client.get(
        "/memory/",
        headers={
            "Authorization": f"Bearer {token_b}"
        }
    )

    assert user_b_memories.status_code == 200
    assert user_b_memories.json() == []

    # User B attempts to update User A's memory
    update_response = client.put(
        f"/memory/{memory_id}",
        headers={
            "Authorization": f"Bearer {token_b}"
        },
        json={
            "title": "Stolen Memory",
            "content": "Trying to modify another user's memory.",
            "category": "Research"
        }
    )

    assert update_response.status_code == 404

    # Verify User A's original memory remains unchanged
    user_a_memories = client.get(
        "/memory/",
        headers={
            "Authorization": f"Bearer {token_a}"
        }
    )

    assert user_a_memories.status_code == 200
    assert len(user_a_memories.json()) == 1
    assert user_a_memories.json()[0]["title"] == "Private Research"


def test_patch_memory(client):
    token = register_and_login(
        client,
        "patch@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Create a memory
    create_response = client.post(
        "/memory/",
        headers=headers,
        json={
            "title": "Original Title",
            "content": "Original memory content.",
            "category": "Learning"
        }
    )

    assert create_response.status_code == 201

    memory_id = create_response.json()["id"]

    # Update only the title
    patch_response = client.patch(
        f"/memory/{memory_id}",
        headers=headers,
        json={
            "title": "Updated Title"
        }
    )

    assert patch_response.status_code == 200

    data = patch_response.json()

    assert data["title"] == "Updated Title"
    assert data["content"] == "Original memory content."
    assert data["category"] == "Learning"


def test_put_memory(client):
    token = register_and_login(
        client,
        "put@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    create_response = client.post(
        "/memory/",
        headers=headers,
        json={
            "title": "Old Title",
            "content": "Old content here.",
            "category": "Learning"
        }
    )

    memory_id = create_response.json()["id"]

    update_response = client.put(
        f"/memory/{memory_id}",
        headers=headers,
        json={
            "title": "New Title",
            "content": "Completely replaced content.",
            "category": "Research"
        }
    )

    assert update_response.status_code == 200

    data = update_response.json()

    assert data["title"] == "New Title"
    assert data["content"] == "Completely replaced content."
    assert data["category"] == "Research"


def test_delete_memory(client):
    token = register_and_login(
        client,
        "delete@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    create_response = client.post(
        "/memory/",
        headers=headers,
        json={
            "title": "Memory to Delete",
            "content": "This memory will be deleted.",
            "category": "Temporary"
        }
    )

    memory_id = create_response.json()["id"]

    delete_response = client.delete(
        f"/memory/{memory_id}",
        headers=headers
    )

    assert delete_response.status_code == 200

    assert delete_response.json()["id"] == memory_id

    # Verify the memory no longer exists
    get_response = client.get(
        "/memory/",
        headers=headers
    )

    assert get_response.status_code == 200
    assert get_response.json() == []


def test_memory_pagination(client):
    token = register_and_login(
        client,
        "pagination@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Create five memories
    for i in range(5):
        response = client.post(
            "/memory/",
            headers=headers,
            json={
                "title": f"Memory {i}",
                "content": f"This is memory number {i}.",
                "category": "Learning"
            }
        )

        assert response.status_code == 201

    # Retrieve only two memories
    response = client.get(
        "/memory/?skip=0&limit=2",
        headers=headers
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    # Skip the first two memories
    response = client.get(
        "/memory/?skip=2&limit=2",
        headers=headers
    )

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["title"] == "Memory 2"


def test_memory_category_filter(client):
    token = register_and_login(
        client,
        "filter@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    memories = [
        {
            "title": "Python Basics",
            "content": "Learning Python programming.",
            "category": "Learning"
        },
        {
            "title": "Neural Networks",
            "content": "Studying neural network architectures.",
            "category": "Research"
        },
        {
            "title": "FastAPI",
            "content": "Building backend APIs.",
            "category": "Learning"
        }
    ]

    for memory in memories:
        client.post(
            "/memory/",
            headers=headers,
            json=memory
        )

    response = client.get(
        "/memory/?category=Learning",
        headers=headers
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 2

    for memory in data:
        assert memory["category"] == "Learning"


def test_invalid_pagination(client):
    token = register_and_login(
        client,
        "invalid-pagination@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Negative skip
    response = client.get(
        "/memory/?skip=-1",
        headers=headers
    )

    assert response.status_code == 422

    # Limit greater than 100
    response = client.get(
        "/memory/?limit=101",
        headers=headers
    )

    assert response.status_code == 422

    # Limit equal to zero
    response = client.get(
        "/memory/?limit=0",
        headers=headers
    )

    assert response.status_code == 422


def test_invalid_memory_creation(client):
    token = register_and_login(
        client,
        "invalid-memory@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Title is too short
    response = client.post(
        "/memory/",
        headers=headers,
        json={
            "title": "AI",
            "content": "Learning artificial intelligence.",
            "category": "Learning"
        }
    )

    assert response.status_code == 422

    # Content is too short
    response = client.post(
        "/memory/",
        headers=headers,
        json={
            "title": "Artificial Intelligence",
            "content": "AI",
            "category": "Learning"
        }
    )

    assert response.status_code == 422


def test_memory_not_found(client):
    token = register_and_login(
        client,
        "notfound@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # GET should return an empty list
    get_response = client.get(
        "/memory/",
        headers=headers
    )

    assert get_response.status_code == 200
    assert get_response.json() == []

    # PUT should return 404
    put_response = client.put(
        "/memory/99999",
        headers=headers,
        json={
            "title": "Updated Memory",
            "content": "Trying to update a nonexistent memory.",
            "category": "Learning"
        }
    )

    assert put_response.status_code == 404

    # PATCH should return 404
    patch_response = client.patch(
        "/memory/99999",
        headers=headers,
        json={
            "title": "Updated Memory"
        }
    )

    assert patch_response.status_code == 404

    # DELETE should return 404
    delete_response = client.delete(
        "/memory/99999",
        headers=headers
    )

    assert delete_response.status_code == 404


def test_empty_patch_request(client):
    token = register_and_login(
        client,
        "empty-patch@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    create_response = client.post(
        "/memory/",
        headers=headers,
        json={
            "title": "Original Memory",
            "content": "This is the original content.",
            "category": "Learning"
        }
    )

    memory_id = create_response.json()["id"]

    response = client.patch(
        f"/memory/{memory_id}",
        headers=headers,
        json={}
    )

    assert response.status_code == 400


def test_patch_null_value(client):
    token = register_and_login(
        client,
        "null-patch@example.com"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    create_response = client.post(
        "/memory/",
        headers=headers,
        json={
            "title": "Original Memory",
            "content": "This content must remain unchanged.",
            "category": "Learning"
        }
    )

    memory_id = create_response.json()["id"]

    response = client.patch(
        f"/memory/{memory_id}",
        headers=headers,
        json={
            "title": None
        }
    )

    assert response.status_code == 422

    get_response = client.get(
        "/memory/",
        headers=headers
    )

    assert get_response.json()[0]["title"] == "Original Memory"
