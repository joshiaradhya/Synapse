"""PostgreSQL-backed login throttling shared by all API instances.

Only HMAC digests of normalized account identity and, when supplied across an
explicit trusted-proxy boundary, client IP are stored.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import math

from sqlalchemy import case, delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.models.login_attempt_bucket import LoginAttemptBucket
from backend.app.services.email_identity import ASCII_EDGE_WHITESPACE

WINDOW = timedelta(minutes=15)
LOCKOUT = timedelta(minutes=15)
ACCOUNT_FAILURE_LIMIT = 5
NETWORK_FAILURE_LIMIT = 60
STALE_BUCKET_AGE = timedelta(days=2)
MAX_PRUNE_PER_REQUEST = 100


def _key_hash(scope: str, identity: str) -> str:
    material = f"synapse-login-throttle:{scope}:{identity}".encode("utf-8")
    return hmac.new(settings.jwt_secret_key.encode("utf-8"), material, hashlib.sha256).hexdigest()


def trusted_network_identity(
    direct_peer: str | None,
    forwarded_for: str | None,
    trusted_proxy_cidrs: str,
) -> str | None:
    """Return an ingress-provided client IP only across an explicit trust boundary.

    The configured proxy must overwrite X-Forwarded-For with a single address;
    arbitrary chains and headers from untrusted peers are ignored.
    """
    try:
        peer = ipaddress.ip_address(direct_peer or "")
    except ValueError:
        return None
    networks = []
    try:
        networks = [
            ipaddress.ip_network(value.strip(), strict=False)
            for value in trusted_proxy_cidrs.split(",")
            if value.strip()
        ]
    except ValueError:
        return None
    if not any(peer.version == network.version and peer in network for network in networks):
        return None
    if not forwarded_for or "," in forwarded_for:
        return None
    try:
        return ipaddress.ip_address(forwarded_for.strip()).compressed
    except ValueError:
        return None


def login_limit_keys(email: str, source_peer: str | None = None) -> tuple[tuple[str, int], ...]:
    # Login form identifiers are not Pydantic-validated. Hash a bounded,
    # canonicalized input even when it is not a valid address so failures for
    # unknown/malformed accounts receive the same throttle behavior.
    normalized = email[:512].strip(ASCII_EDGE_WHITESPACE).lower()
    keys = [(_key_hash("account", normalized), ACCOUNT_FAILURE_LIMIT)]
    if source_peer:
        peer = source_peer[:255]
        keys.append((_key_hash("network", peer), NETWORK_FAILURE_LIMIT))
    return tuple(keys)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def prune_expired_login_buckets(db: Session, *, now: datetime | None = None) -> int:
    cutoff = (now or _now()) - STALE_BUCKET_AGE
    stale_keys = select(LoginAttemptBucket.key_hash).where(
        LoginAttemptBucket.updated_at < cutoff
    ).order_by(LoginAttemptBucket.updated_at).limit(MAX_PRUNE_PER_REQUEST)
    result = db.execute(delete(LoginAttemptBucket).where(LoginAttemptBucket.key_hash.in_(stale_keys)))
    return int(result.rowcount or 0)


def _dialect_insert(db: Session):
    dialect_name = db.get_bind().dialect.name
    if dialect_name == "postgresql":
        return postgres_insert(LoginAttemptBucket)
    if dialect_name == "sqlite":
        return sqlite_insert(LoginAttemptBucket)
    raise RuntimeError("Login throttling requires PostgreSQL or SQLite")


def reserve_login_attempt(
    db: Session, email: str, source_peer: str | None = None, *, now: datetime | None = None
) -> int | None:
    """Atomically reserve an attempt before password verification.

    Reserving before Argon2 closes the concurrent-request window where many
    requests could all pass a stale read of the same counter. Successful
    authentication clears the buckets after verification.
    """
    current = now or _now()
    stale_before = current - WINDOW
    blocked_until = current + LOCKOUT

    limits = login_limit_keys(email, source_peer)
    for key_hash, limit in limits:
        statement = _dialect_insert(db).values(
            key_hash=key_hash,
            failure_count=1,
            window_started_at=current,
            blocked_until=None,
            updated_at=current,
        )
        currently_blocked = LoginAttemptBucket.blocked_until > current
        expired_window = LoginAttemptBucket.window_started_at <= stale_before
        next_count = case(
            (currently_blocked, LoginAttemptBucket.failure_count + 1),
            (expired_window, 1),
            else_=LoginAttemptBucket.failure_count + 1,
        )
        next_block = case(
            (currently_blocked, LoginAttemptBucket.blocked_until),
            (expired_window, None),
            (next_count >= limit, blocked_until),
            else_=LoginAttemptBucket.blocked_until,
        )
        db.execute(statement.on_conflict_do_update(
            index_elements=[LoginAttemptBucket.key_hash],
            set_={
                "failure_count": next_count,
                "window_started_at": case(
                    (currently_blocked, LoginAttemptBucket.window_started_at),
                    (expired_window, current),
                    else_=LoginAttemptBucket.window_started_at,
                ),
                "blocked_until": next_block,
                "updated_at": current,
            },
        ))
    buckets = db.execute(
        select(LoginAttemptBucket.key_hash, LoginAttemptBucket.failure_count,
               LoginAttemptBucket.blocked_until)
        .where(LoginAttemptBucket.key_hash.in_([key for key, _limit in limits]))
    ).all()
    retry_after = 0
    for key_hash, failure_count, blocked_until in buckets:
        limit = next(limit for candidate, limit in limits if candidate == key_hash)
        if blocked_until is not None:
            blocked_until = _as_utc(blocked_until)
        if failure_count > limit and blocked_until is not None and blocked_until > current:
            retry_after = max(retry_after, max(1, math.ceil((blocked_until - current).total_seconds())))
    return retry_after or None


def clear_login_failures(db: Session, email: str, source_peer: str | None = None) -> None:
    keys = [key for key, _limit in login_limit_keys(email, source_peer)]
    db.execute(delete(LoginAttemptBucket).where(LoginAttemptBucket.key_hash.in_(keys)))
