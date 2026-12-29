"""User identity, entitlement checks, shared inference allowance, and privacy-safe metering.

The database is the source of truth for keys and quotas. Ollama sees only a
server-selected model request; it never receives Synapse API keys or user plan
claims. Reservation commits happen before inference so no database transaction
is held open while shared model infrastructure is running.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import logging
import secrets
import time
import uuid

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.models.ai_gateway import AiApiKey, AiApiKeyEvent, AiEntitlementEvent, AiRateLimitEvent, AiUsageEvent, AiUsageReservation, AiUserEntitlement
from backend.app.models.user import User

KEY_LIFETIME = timedelta(days=365)
RESERVATION_LIFETIME = timedelta(minutes=10)
logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _dialect_insert(db: Session, model):
    name = db.get_bind().dialect.name
    if name == "postgresql":
        return pg_insert(model)
    if name == "sqlite":
        return sqlite_insert(model)
    raise RuntimeError("The AI Gateway requires PostgreSQL or SQLite")


def _ensure_entitlement(db: Session, user_id: int) -> AiUserEntitlement:
    statement = _dialect_insert(db, AiUserEntitlement).values(user_id=user_id)
    db.execute(statement.on_conflict_do_nothing(index_elements=[AiUserEntitlement.user_id]))
    entitlement = db.get(AiUserEntitlement, user_id)
    if entitlement is None:
        raise RuntimeError("AI entitlement could not be loaded")
    return entitlement


def _plan_limits(plan: str) -> dict[str, int]:
    prefix = "student" if plan == "student" else "personal"
    return {
        "requests_per_minute": getattr(settings, f"{prefix}_requests_per_minute"),
        "daily_request_limit": getattr(settings, f"{prefix}_daily_request_limit"),
        "monthly_request_limit": getattr(settings, f"{prefix}_monthly_request_limit"),
        "concurrent_request_limit": getattr(settings, f"{prefix}_concurrent_request_limit"),
    }


def _sync_entitlement_snapshot(entitlement: AiUserEntitlement, limits: dict[str, int]) -> None:
    entitlement.requests_per_minute = limits["requests_per_minute"]
    entitlement.daily_request_limit = limits["daily_request_limit"]
    entitlement.monthly_request_limit = limits["monthly_request_limit"]
    entitlement.concurrent_request_limit = limits["concurrent_request_limit"]


def _effective_plan(entitlement: AiUserEntitlement, now: datetime) -> str:
    if entitlement.plan == "student" and entitlement.status == "active" and entitlement.expires_at:
        if _as_utc(entitlement.expires_at) > now:
            return "student"
    return "personal"


def _expire_student_entitlement(db: Session, entitlement: AiUserEntitlement, now: datetime) -> bool:
    if (
        entitlement.plan != "student"
        or entitlement.status != "active"
        or entitlement.expires_at is None
        or _as_utc(entitlement.expires_at) > now
    ):
        return False
    entitlement.status = "expired"
    db.add(AiEntitlementEvent(
        user_id=entitlement.user_id,
        actor_user_id=None,
        action="student_expired",
        previous_plan="student",
        new_plan="student",
        previous_status="active",
        new_status="expired",
        expires_at=entitlement.expires_at,
        reason="Student entitlement expired automatically.",
    ))
    return True


def grant_student_entitlement(db: Session, *, user_id: int, actor_user_id: int, expires_at: datetime, reason: str) -> AiUserEntitlement:
    if user_id == actor_user_id:
        raise HTTPException(status_code=403, detail="Operators cannot grant Student access to their own account")
    if _as_utc(expires_at) <= utc_now():
        raise HTTPException(status_code=422, detail="Student access expiration must be in the future")
    db.rollback()
    if db.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        raise HTTPException(status_code=404, detail="Account not found")
    entitlement = _ensure_entitlement(db, user_id)
    now = utc_now()
    _expire_student_entitlement(db, entitlement, now)
    if entitlement.plan == "student" and entitlement.status == "active":
        raise HTTPException(status_code=409, detail="Student access is already active; use the extension operation")
    previous_plan, previous_status = entitlement.plan, entitlement.status
    entitlement.plan = "student"
    entitlement.status = "active"
    entitlement.expires_at = _as_utc(expires_at)
    _sync_entitlement_snapshot(entitlement, _plan_limits("student"))
    db.add(AiEntitlementEvent(
        user_id=user_id,
        actor_user_id=actor_user_id,
        action="student_reactivated" if previous_plan == "student" else "student_granted",
        previous_plan=previous_plan,
        new_plan="student",
        previous_status=previous_status,
        new_status="active",
        expires_at=entitlement.expires_at,
        reason=reason.strip(),
    ))
    db.commit()
    db.refresh(entitlement)
    return entitlement


def extend_student_entitlement(db: Session, *, user_id: int, actor_user_id: int, expires_at: datetime, reason: str) -> AiUserEntitlement:
    if user_id == actor_user_id:
        raise HTTPException(status_code=403, detail="Operators cannot extend Student access on their own account")
    db.rollback()
    if db.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        raise HTTPException(status_code=404, detail="Account not found")
    entitlement = _ensure_entitlement(db, user_id)
    now = utc_now()
    expired_now = _expire_student_entitlement(db, entitlement, now)
    if entitlement.plan != "student" or entitlement.status != "active" or entitlement.expires_at is None:
        if expired_now:
            db.commit()
        raise HTTPException(status_code=409, detail="Only active Student access can be extended")
    normalized_expiry = _as_utc(expires_at)
    if normalized_expiry <= _as_utc(entitlement.expires_at):
        raise HTTPException(status_code=422, detail="New expiration must be later than the current expiration")
    entitlement.expires_at = normalized_expiry
    db.add(AiEntitlementEvent(
        user_id=user_id,
        actor_user_id=actor_user_id,
        action="student_extended",
        previous_plan="student",
        new_plan="student",
        previous_status="active",
        new_status="active",
        expires_at=normalized_expiry,
        reason=reason.strip(),
    ))
    db.commit()
    db.refresh(entitlement)
    return entitlement


def revoke_student_entitlement(db: Session, *, user_id: int, actor_user_id: int, reason: str) -> AiUserEntitlement:
    if user_id == actor_user_id:
        raise HTTPException(status_code=403, detail="Operators cannot revoke Student access from their own account")
    db.rollback()
    if db.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        raise HTTPException(status_code=404, detail="Account not found")
    entitlement = _ensure_entitlement(db, user_id)
    now = utc_now()
    expired_now = _expire_student_entitlement(db, entitlement, now)
    if entitlement.plan != "student" or entitlement.status != "active":
        if expired_now:
            db.commit()
        raise HTTPException(status_code=409, detail="Only active Student access can be revoked")
    entitlement.status = "revoked"
    _sync_entitlement_snapshot(entitlement, _plan_limits("personal"))
    db.add(AiEntitlementEvent(
        user_id=user_id,
        actor_user_id=actor_user_id,
        action="student_revoked",
        previous_plan="student",
        new_plan="student",
        previous_status="active",
        new_status="revoked",
        expires_at=entitlement.expires_at,
        reason=reason.strip(),
    ))
    db.commit()
    db.refresh(entitlement)
    return entitlement


def _new_key() -> tuple[str, str, str]:
    secret = f"syn_live_{secrets.token_urlsafe(32)}"
    digest = hashlib.sha256(secret.encode("ascii")).hexdigest()
    return secret, digest, secret[:16]


def provision_initial_user_key(db: Session, user_id: int) -> str:
    """Provision a newly-created free account's first key in its account transaction."""
    secret, digest, prefix = _new_key()
    now = utc_now()
    record = AiApiKey(
        user_id=user_id,
        key_hash=digest,
        key_prefix=prefix,
        created_at=now,
        expires_at=now + KEY_LIFETIME,
    )
    db.add(record)
    db.flush()
    db.add(AiApiKeyEvent(user_id=user_id, api_key_id=record.id, action="created"))
    _ensure_entitlement(db, user_id)
    return secret


def create_user_api_key(db: Session, user_id: int, *, rotate: bool = False) -> dict:
    db.rollback()
    if db.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        raise HTTPException(status_code=404, detail="Account not found")
    now = utc_now()
    existing = db.scalar(select(AiApiKey).where(
        AiApiKey.user_id == user_id,
        AiApiKey.revoked_at.is_(None),
    ).with_for_update())
    if existing is not None and not rotate and (existing.expires_at is None or _as_utc(existing.expires_at) > now):
        raise HTTPException(status_code=409, detail="An active API key already exists. Rotate it to replace the key.")
    if existing is not None:
        existing.revoked_at = now
    secret, digest, prefix = _new_key()
    record = AiApiKey(
        user_id=user_id,
        key_hash=digest,
        key_prefix=prefix,
        created_at=now,
        expires_at=now + KEY_LIFETIME,
    )
    db.add(record)
    db.flush()
    db.add(AiApiKeyEvent(user_id=user_id, api_key_id=record.id, action="rotated" if existing else "created"))
    _ensure_entitlement(db, user_id)
    db.commit()
    return {
        "api_key": secret,
        "key_prefix": prefix,
        "created_at": now.isoformat(),
        "expires_at": record.expires_at.isoformat(),
        "shown_once": True,
    }


def revoke_user_api_key(db: Session, user_id: int) -> bool:
    db.rollback()
    db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    record = db.scalar(select(AiApiKey).where(
        AiApiKey.user_id == user_id,
        AiApiKey.revoked_at.is_(None),
    ).with_for_update())
    if record is None:
        db.rollback()
        return False
    record.revoked_at = utc_now()
    db.add(AiApiKeyEvent(user_id=user_id, api_key_id=record.id, action="revoked"))
    db.commit()
    return True


def api_key_metadata(db: Session, user_id: int) -> dict:
    record = db.scalar(select(AiApiKey).where(
        AiApiKey.user_id == user_id,
        AiApiKey.revoked_at.is_(None),
        (AiApiKey.expires_at.is_(None) | (AiApiKey.expires_at > utc_now())),
    ).order_by(AiApiKey.created_at.desc()).limit(1))
    entitlement = db.get(AiUserEntitlement, user_id)
    now = utc_now()
    plan = _effective_plan(entitlement, now) if entitlement else "personal"
    return {
        "active": record is not None,
        "key_prefix": record.key_prefix if record else None,
        "created_at": record.created_at.isoformat() if record else None,
        "expires_at": record.expires_at.isoformat() if record and record.expires_at else None,
        "plan": plan,
    }


def user_usage_summary(db: Session, user_id: int) -> dict:
    now = utc_now()
    db.rollback()
    if db.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        raise HTTPException(status_code=401, detail="Authentication is required")
    entitlement = _ensure_entitlement(db, user_id)
    expired_now = _expire_student_entitlement(db, entitlement, now)
    if expired_now:
        # Persist expiry and its audit event, then re-acquire the account lock
        # before evaluating limits so an operator grant cannot race this request.
        db.commit()
        db.scalar(select(User.id).where(User.id == user_id).with_for_update())
        now = utc_now()
        entitlement = _ensure_entitlement(db, user_id)
    plan = _effective_plan(entitlement, now)
    limits = _plan_limits(plan)
    _sync_entitlement_snapshot(entitlement, limits)
    db.commit()
    minute_start = now - timedelta(minutes=1)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)

    def used_since(start: datetime) -> int:
        return int(db.scalar(select(func.count()).select_from(AiUsageEvent).where(
            AiUsageEvent.user_id == user_id, AiUsageEvent.created_at >= start,
        )) or 0)

    active = int(db.scalar(select(func.count()).select_from(AiUsageReservation).where(
        AiUsageReservation.user_id == user_id, AiUsageReservation.expires_at > now,
    )) or 0)
    return {
        "plan": plan,
        "subscription_status": entitlement.status,
        "subscription_expires_at": entitlement.expires_at.isoformat() if entitlement.expires_at else None,
        "requests_last_minute": used_since(minute_start),
        "requests_per_minute_limit": limits["requests_per_minute"],
        "requests_today": used_since(day_start),
        "daily_request_limit": limits["daily_request_limit"],
        "requests_this_month": used_since(month_start),
        "monthly_request_limit": limits["monthly_request_limit"],
        "active_requests": active,
        "concurrent_request_limit": limits["concurrent_request_limit"],
    }


def authenticate_api_key(db: Session, raw_key: str | None) -> int:
    if not isinstance(raw_key, str) or not 40 <= len(raw_key) <= 100 or not raw_key.startswith("syn_live_"):
        raise HTTPException(status_code=401, detail="A valid Synapse API key is required")
    try:
        material = raw_key.encode("ascii")
    except UnicodeEncodeError:
        raise HTTPException(status_code=401, detail="A valid Synapse API key is required") from None
    digest = hashlib.sha256(material).hexdigest()
    now = utc_now()
    record = db.scalar(select(AiApiKey).where(
        AiApiKey.key_hash == digest,
        AiApiKey.revoked_at.is_(None),
        (AiApiKey.expires_at.is_(None) | (AiApiKey.expires_at > now)),
    ))
    if record is None:
        raise HTTPException(status_code=401, detail="A valid Synapse API key is required")
    record.last_used_at = now
    db.commit()
    return record.user_id


def reserve_ai_request(db: Session, user_id: int, request_id: str) -> AiUserEntitlement:
    """Atomically reserve plan allowance and one distributed in-flight slot."""
    now = utc_now()
    db.rollback()
    if db.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        raise HTTPException(status_code=401, detail="Authentication is required")
    entitlement = _ensure_entitlement(db, user_id)
    expired_now = _expire_student_entitlement(db, entitlement, now)
    if expired_now:
        db.commit()
        db.scalar(select(User.id).where(User.id == user_id).with_for_update())
        now = utc_now()
        entitlement = _ensure_entitlement(db, user_id)
    effective_plan = _effective_plan(entitlement, now)
    limits = _plan_limits(effective_plan)
    _sync_entitlement_snapshot(entitlement, limits)
    db.execute(delete(AiUsageReservation).where(AiUsageReservation.expires_at <= now))
    db.execute(delete(AiRateLimitEvent).where(AiRateLimitEvent.minute_bucket < now - timedelta(days=30)))
    minute_start = now - timedelta(minutes=1)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)

    def total_since(start: datetime) -> int:
        events = db.scalar(select(func.count()).select_from(AiUsageEvent).where(
            AiUsageEvent.user_id == user_id,
            AiUsageEvent.created_at >= start,
        )) or 0
        reserved = db.scalar(select(func.count()).select_from(AiUsageReservation).where(
            AiUsageReservation.user_id == user_id,
            AiUsageReservation.created_at >= start,
            AiUsageReservation.expires_at > now,
        )) or 0
        return int(events + reserved)

    active = db.scalar(select(func.count()).select_from(AiUsageReservation).where(
        AiUsageReservation.user_id == user_id,
        AiUsageReservation.expires_at > now,
    )) or 0
    rejection: tuple[str, str, str] | None = None
    if active >= limits["concurrent_request_limit"]:
        rejection = ("concurrency", "Your concurrent AI request limit has been reached.", "2")
    elif total_since(minute_start) >= limits["requests_per_minute"]:
        rejection = ("rate", "Your AI request rate limit has been reached.", "60")
    elif total_since(day_start) >= limits["daily_request_limit"]:
        rejection = ("daily", "Your daily AI allowance has been used.", "3600")
    elif total_since(month_start) >= limits["monthly_request_limit"]:
        rejection = ("monthly", "Your monthly AI allowance has been used.", "3600")
    if rejection is not None:
        category, detail, retry_after = rejection
        db.rollback()
        db.execute(delete(AiRateLimitEvent).where(AiRateLimitEvent.minute_bucket < now - timedelta(days=30)))
        bucket = now.replace(second=0, microsecond=0)
        insert = _dialect_insert(db, AiRateLimitEvent).values(
            user_id=user_id,
            category=category,
            minute_bucket=bucket,
            event_count=1,
        )
        db.execute(insert.on_conflict_do_update(
            index_elements=[AiRateLimitEvent.user_id, AiRateLimitEvent.category, AiRateLimitEvent.minute_bucket],
            set_={"event_count": AiRateLimitEvent.event_count + 1},
        ))
        db.commit()
        raise HTTPException(status_code=429, detail=detail, headers={"Retry-After": retry_after})
    db.add(AiUsageReservation(
        user_id=user_id,
        request_id=request_id,
        created_at=now,
        expires_at=now + RESERVATION_LIFETIME,
    ))
    db.commit()
    db.refresh(entitlement)
    return entitlement


def record_ai_usage(
    db: Session,
    *,
    user_id: int,
    request_id: str,
    provider: str,
    model: str,
    input_chars: int,
    output_chars: int,
    latency_ms: int,
    status: str,
    error_category: str | None = None,
) -> None:
    db.rollback()
    db.execute(delete(AiUsageReservation).where(
        AiUsageReservation.user_id == user_id,
        AiUsageReservation.request_id == request_id,
    ))
    db.add(AiUsageEvent(
        user_id=user_id,
        request_id=request_id,
        provider=provider[:32],
        model=model[:120],
        input_tokens_estimated=max(0, (input_chars + 3) // 4),
        output_tokens_estimated=max(0, (output_chars + 3) // 4),
        latency_ms=max(0, latency_ms),
        status=status,
        error_category=error_category[:64] if error_category else None,
    ))
    db.commit()


def metered_embedding_provider(db: Session, user_id: int, provider, model: str | None):
    """Wrap an embedding adapter so memory and Learning inference shares quotas."""
    if provider is None:
        return None

    class MeteredEmbeddingProvider:
        def embed_texts(self, texts: list[str]) -> list[list[float]]:
            request_id = new_request_id()
            started = time.perf_counter()
            reserve_ai_request(db, user_id, request_id)
            status_value = "failed"
            error_category: str | None = None
            vectors: list[list[float]] | None = None
            try:
                vectors = provider.embed_texts(texts)
                status_value = "succeeded"
                return vectors
            except Exception as error:
                error_category = type(error).__name__
                raise
            finally:
                try:
                    record_ai_usage(
                        db,
                        user_id=user_id,
                        request_id=request_id,
                        provider="ollama",
                        model=model or "unconfigured-embedding",
                        input_chars=sum(len(value) for value in texts),
                        output_chars=0,
                        latency_ms=int((time.perf_counter() - started) * 1000),
                        status=status_value,
                        error_category=error_category,
                    )
                except Exception:
                    db.rollback()
                    logger.warning("ai_embedding_usage_record_failed request_id=%s", request_id)

    return MeteredEmbeddingProvider()


def new_request_id() -> str:
    return str(uuid.uuid4())
