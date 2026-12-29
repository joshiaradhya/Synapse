from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from backend.app import config
from backend.app.routers import auth
from backend.app.models.user import User


def test_google_identity_is_verified_against_signature_audience_issuer_nonce_and_email(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(config.settings, "google_client_id", "synapse-test-client")

    class Key:
        key = private_key.public_key()

    class Jwks:
        def __init__(self, *_args, **_kwargs):
            pass

        def get_signing_key_from_jwt(self, _token):
            return Key()

    monkeypatch.setattr(auth.jwt, "PyJWKClient", Jwks)
    now = datetime.now(timezone.utc)

    def make_token(**overrides):
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "synapse-test-client",
            "sub": "google-subject-1",
            "email": "oidc-user@example.com",
            "email_verified": True,
            "nonce": "a" * 32,
            "iat": now,
            "exp": now + timedelta(minutes=5),
        }
        claims.update(overrides)
        return jwt.encode(claims, private_key, algorithm="RS256")

    verified = auth._verify_google_id_token(make_token(), "a" * 32)
    assert verified["sub"] == "google-subject-1"
    for token, nonce in [
        (make_token(aud="different-client"), "a" * 32),
        (make_token(iss="https://attacker.example"), "a" * 32),
        (make_token(), "b" * 32),
        (make_token(email_verified=False), "a" * 32),
    ]:
        with pytest.raises(HTTPException):
            auth._verify_google_id_token(token, nonce)


def test_google_login_creates_verified_account_and_links_existing_account(client, db_session, monkeypatch):
    claims = {
        "sub": "google-subject-2",
        "email": "LINK-ME@example.com",
        "email_verified": True,
        "iss": "https://accounts.google.com",
    }
    monkeypatch.setattr(auth, "_verify_google_id_token", lambda _token, _nonce: claims)

    registered = client.post(
        "/auth/register",
        json={"email": "link-me@example.com", "password": "SecurePassword123"},
    )
    assert registered.status_code == 201

    linked = client.post("/auth/google", json={"id_token": "test-id-token-value", "nonce": "n" * 32})
    assert linked.status_code == 200
    user = db_session.query(User).filter(User.email == "link-me@example.com").one()
    assert user.google_sub == "google-subject-2"

    password_login = client.post(
        "/auth/login", data={"username": "link-me@example.com", "password": "SecurePassword123"}
    )
    assert password_login.status_code == 200


def test_google_login_creates_new_account_without_plaintext_password(client, db_session, monkeypatch):
    from backend.app.models.ai_gateway import AiApiKey, AiUserEntitlement

    monkeypatch.setattr(auth, "_verify_google_id_token", lambda _token, _nonce: {
        "sub": "google-subject-new", "email": "new-google@example.com", "email_verified": True,
        "iss": "https://accounts.google.com",
    })
    response = client.post("/auth/google", json={"id_token": "test-id-token-value", "nonce": "n" * 32})
    assert response.status_code == 200
    user = db_session.query(User).filter(User.email == "new-google@example.com").one()
    assert user.google_sub == "google-subject-new"
    assert user.password_hash.startswith("$argon2")
    assert db_session.query(AiApiKey).filter(AiApiKey.user_id == user.id, AiApiKey.revoked_at.is_(None)).count() == 1
    assert db_session.get(AiUserEntitlement, user.id).plan == "personal"
    assert "password" not in response.text.lower()
