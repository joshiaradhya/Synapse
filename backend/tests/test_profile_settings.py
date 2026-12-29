from backend.app.models.profile import UserProfile


def _token(client, email):
    client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    response = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    assert response.status_code == 200
    return response.json()["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_profile_defaults_and_partial_updates_are_user_scoped(client, db_session):
    assert client.get("/profile/").status_code == 401
    first = _token(client, "profile-one@example.com")
    second = _token(client, "profile-two@example.com")
    first_headers = _auth(first)

    initial = client.get("/profile/", headers=first_headers)
    assert initial.status_code == 200
    assert initial.json()["email"] == "profile-one@example.com"
    assert initial.json()["language_code"] == "en"
    assert initial.json()["timezone"] == "UTC"
    assert initial.json()["avatar_url"] is None

    saved = client.patch("/profile/", headers=first_headers, json={
        "display_name": "Researcher",
        "username": "Case_Study",
        "bio": "Working across several fields.",
        "language_code": "en-GB",
        "timezone": "Europe/London",
        "country_code": "gb",
    })
    assert saved.status_code == 200
    assert saved.json()["username"] == "case_study"
    assert saved.json()["country_code"] == "GB"
    assert saved.json()["display_name"] == "Researcher"
    assert saved.json()["timezone"] == "Europe/London"

    other = client.get("/profile/", headers=_auth(second)).json()
    assert other["username"] is None
    assert other["display_name"] is None
    assert db_session.query(UserProfile).count() == 1


def test_profile_validates_username_timezone_and_duplicate_identity(client):
    first = _token(client, "profile-validate-one@example.com")
    second = _token(client, "profile-validate-two@example.com")
    assert client.patch("/profile/", headers=_auth(first), json={"username": "shared_name"}).status_code == 200
    duplicate = client.patch("/profile/", headers=_auth(second), json={"username": "SHARED_NAME"})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"].startswith("The profile conflicts")
    invalid_tz = client.patch("/profile/", headers=_auth(second), json={"timezone": "Mars/Olympus"})
    assert invalid_tz.status_code == 422
    invalid_path_tz = client.patch(
        "/profile/", headers=_auth(second), json={"timezone": "../etc/localtime"}
    )
    assert invalid_path_tz.status_code == 422
    invalid_username = client.patch("/profile/", headers=_auth(second), json={"username": "name with spaces"})
    assert invalid_username.status_code == 422


def test_profile_avatar_is_bounded_and_account_scoped(client):
    first = _token(client, "avatar-one@example.com")
    second = _token(client, "avatar-two@example.com")
    png = b"\x89PNG\r\n\x1a\n" + b"synthetic-test-image"
    uploaded = client.put("/profile/avatar", headers=_auth(first), files={"image": ("avatar.png", png, "image/png")})
    assert uploaded.status_code == 200
    assert uploaded.json()["avatar_url"] == "/api/profile/avatar"
    image = client.get("/profile/avatar", headers=_auth(first))
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.content == png
    assert client.get("/profile/avatar", headers=_auth(second)).status_code == 404
    assert client.delete("/profile/avatar", headers=_auth(first)).status_code == 204
    assert client.get("/profile/avatar", headers=_auth(first)).status_code == 404


def test_profile_rejects_unsupported_or_oversized_avatar(client):
    token = _token(client, "avatar-invalid@example.com")
    bad_type = client.put("/profile/avatar", headers=_auth(token), files={"image": ("image.svg", b"<svg/>", "image/svg+xml")})
    assert bad_type.status_code == 415
    too_large = client.put("/profile/avatar", headers=_auth(token), files={"image": ("large.png", b"\x89PNG\r\n\x1a\n" + b"x" * (2 * 1024 * 1024), "image/png")})
    assert too_large.status_code == 413


def test_settings_defaults_validation_and_global_preferences(client):
    token = _token(client, "settings-complete@example.com")
    headers = _auth(token)
    other = _token(client, "settings-other@example.com")
    defaults = client.get("/settings/", headers=headers)
    assert defaults.status_code == 200
    assert defaults.json()["density"] == "comfortable"
    assert defaults.json()["font_scale"] == 100
    updated = client.patch("/settings/", headers=headers, json={
        "appearance": "system", "accent_color": "teal", "density": "compact",
        "font_scale": 110, "reduced_motion": True, "high_contrast": True,
        "default_landing_page": "research",
    })
    assert updated.status_code == 200
    assert updated.json()["appearance"] == "system"
    assert updated.json()["accent_color"] == "teal"
    assert updated.json()["default_landing_page"] == "research"
    assert client.get("/settings/", headers=_auth(other)).json()["default_landing_page"] == "home"
    invalid = client.patch("/settings/", headers=headers, json={"accent_color": "neon"})
    assert invalid.status_code == 422
