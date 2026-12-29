from backend.app.services.login_throttle import login_limit_keys, trusted_network_identity


def test_spoofed_forwarded_ip_is_ignored_from_untrusted_peer():
    assert trusted_network_identity(
        "198.51.100.12", "203.0.113.44", "10.0.0.0/8"
    ) is None


def test_login_ignores_spoofed_ip_headers_from_shared_bff_peer(client, db_session, monkeypatch):
    from backend.app.models.login_attempt_bucket import LoginAttemptBucket
    from backend.app.routers import auth as auth_router

    email = "bff-throttle-identity@example.com"
    assert client.post(
        "/auth/register", json={"email": email, "password": "SecurePassword123"}
    ).status_code == 201
    monkeypatch.setattr(auth_router.settings, "trusted_proxy_cidrs", "10.0.0.0/8")
    response = client.post(
        "/auth/login",
        data={"username": email, "password": "wrong"},
        headers={
            "X-Forwarded-For": "203.0.113.40",
            "Forwarded": "for=203.0.113.41;proto=https",
        },
    )
    assert response.status_code == 401
    forwarded_network_key = login_limit_keys(email, "203.0.113.40")[1][0]
    assert db_session.get(LoginAttemptBucket, forwarded_network_key) is None


def test_untrusted_or_missing_identity_does_not_create_shared_network_bucket():
    assert trusted_network_identity("10.2.0.8", None, "10.0.0.0/8") is None
    assert trusted_network_identity("10.2.0.8", "198.51.100.1, 203.0.113.2", "10.0.0.0/8") is None
    assert trusted_network_identity("10.2.0.8", "not-an-ip", "10.0.0.0/8") is None

    first = login_limit_keys("one@example.com")
    second = login_limit_keys("two@example.com")
    assert len(first) == len(second) == 1
    assert first[0][0] != second[0][0]


def test_shared_bff_without_trusted_client_identity_cannot_share_network_bucket():
    # The BFF socket address is not used unless it is a configured proxy and it
    # supplies the single client address under the documented ingress contract.
    assert trusted_network_identity("10.2.0.8", None, "") is None
    assert login_limit_keys("alice@example.com") != login_limit_keys("bob@example.com")


def test_network_bucket_uses_only_valid_single_ip_from_configured_proxy():
    identity = trusted_network_identity("10.2.0.8", "2001:db8::7", "10.0.0.0/8")
    assert identity == "2001:db8::7"
    assert login_limit_keys("alice@example.com", identity)[1][1] == 60


def test_account_buckets_remain_independent_without_trusted_network_identity(db_session):
    from backend.app.services.login_throttle import reserve_login_attempt

    for _ in range(5):
        assert reserve_login_attempt(db_session, "one@example.com") is None
    assert reserve_login_attempt(db_session, "two@example.com") is None
    assert reserve_login_attempt(db_session, "one@example.com") is not None


def test_expired_window_does_not_erase_active_lockout(db_session):
    from datetime import datetime, timedelta, timezone
    from backend.app.models.login_attempt_bucket import LoginAttemptBucket
    from backend.app.services.login_throttle import reserve_login_attempt

    start = datetime(2026, 2, 1, 12, 0, tzinfo=timezone.utc)
    email = "lockout-overlap@example.com"
    for index in range(4):
        assert reserve_login_attempt(db_session, email, now=start + timedelta(seconds=index)) is None
    # 5th failure occurs at T+10m, extending blocked_until to T+25m while window_started_at remains T+0m.
    fifth_at = start + timedelta(minutes=10)
    assert reserve_login_attempt(db_session, email, now=fifth_at) is None
    db_session.commit()

    # Exact window expiry (T+15m) overlaps active lockout (T+25m).
    at_window_expiry = start + timedelta(minutes=15)
    retry_exact = reserve_login_attempt(db_session, email, now=at_window_expiry)
    assert retry_exact == 600
    db_session.commit()

    # Past window expiry (T+16m) still overlaps active lockout (T+25m).
    after_window_expiry = start + timedelta(minutes=16)
    retry_after = reserve_login_attempt(db_session, email, now=after_window_expiry)
    assert retry_after == 540
    db_session.commit()

    key = login_limit_keys(email)[0][0]
    bucket = db_session.get(LoginAttemptBucket, key)
    assert bucket is not None
    assert bucket.failure_count == 7
    blocked = bucket.blocked_until
    if blocked.tzinfo is None:
        blocked = blocked.replace(tzinfo=timezone.utc)
    assert blocked == start + timedelta(minutes=25)


def test_lockout_subsecond_remaining_and_exact_expiry_boundary(db_session):
    from datetime import datetime, timedelta, timezone
    from backend.app.models.login_attempt_bucket import LoginAttemptBucket
    from backend.app.services.login_throttle import reserve_login_attempt

    start = datetime(2026, 2, 1, 13, 0, tzinfo=timezone.utc)
    email = "lockout-boundary@example.com"
    for _ in range(4):
        assert reserve_login_attempt(db_session, email, now=start) is None
    fifth_at = start + timedelta(minutes=10)
    assert reserve_login_attempt(db_session, email, now=fifth_at) is None
    db_session.commit()

    # 250ms before blocked_until expires: must remain blocked with Retry-After >= 1.
    almost_expired = fifth_at + timedelta(minutes=15) - timedelta(milliseconds=250)
    assert reserve_login_attempt(db_session, email, now=almost_expired) == 1
    db_session.commit()

    # Exactly at blocked_until (and past expired window): resets cleanly and allows attempt.
    exact_expiry = fifth_at + timedelta(minutes=15)
    assert reserve_login_attempt(db_session, email, now=exact_expiry) is None
    db_session.commit()

    key = login_limit_keys(email)[0][0]
    bucket = db_session.get(LoginAttemptBucket, key)
    assert bucket is not None
    assert bucket.failure_count == 1
    assert bucket.blocked_until is None


def test_network_bucket_active_lockout_survives_window_expiry(db_session, monkeypatch):
    from datetime import datetime, timedelta, timezone
    import backend.app.services.login_throttle as throttle

    monkeypatch.setattr(throttle, "NETWORK_FAILURE_LIMIT", 2)
    start = datetime(2026, 2, 1, 14, 0, tzinfo=timezone.utc)
    assert throttle.reserve_login_attempt(db_session, "first@example.com", "203.0.113.9", now=start) is None
    assert throttle.reserve_login_attempt(
        db_session, "second@example.com", "203.0.113.9", now=start + timedelta(minutes=10)
    ) is None
    db_session.commit()

    # Different account on same trusted-proxy network IP stays locked after window expiry.
    retry = throttle.reserve_login_attempt(
        db_session, "third@example.com", "203.0.113.9", now=start + timedelta(minutes=16)
    )
    assert retry == 540
