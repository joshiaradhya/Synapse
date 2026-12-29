from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class AiUserEntitlement(Base):
    """Server-owned AI allowance; user input never controls plan or limits."""

    __tablename__ = "ai_user_entitlements"
    __table_args__ = (
        CheckConstraint("plan IN ('personal', 'student')", name="ck_ai_user_entitlements_supported_plan"),
        CheckConstraint("status IN ('active', 'expired', 'revoked')", name="ck_ai_user_entitlements_status"),
        CheckConstraint("plan != 'student' OR expires_at IS NOT NULL", name="ck_ai_user_entitlements_student_expiry"),
        CheckConstraint("requests_per_minute > 0 AND daily_request_limit > 0 AND monthly_request_limit > 0", name="ck_ai_user_entitlements_positive_limits"),
        CheckConstraint("concurrent_request_limit > 0", name="ck_ai_user_entitlements_positive_concurrency"),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    plan: Mapped[str] = mapped_column(String(16), default="personal", server_default="personal", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requests_per_minute: Mapped[int] = mapped_column(Integer, default=5, server_default="5", nullable=False)
    daily_request_limit: Mapped[int] = mapped_column(Integer, default=100, server_default="100", nullable=False)
    monthly_request_limit: Mapped[int] = mapped_column(Integer, default=2000, server_default="2000", nullable=False)
    concurrent_request_limit: Mapped[int] = mapped_column(Integer, default=2, server_default="2", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AiEntitlementEvent(Base):
    """Operator/system audit history for entitlement lifecycle changes."""

    __tablename__ = "ai_entitlement_events"
    __table_args__ = (
        CheckConstraint(
            "action IN ('student_granted', 'student_reactivated', 'student_extended', 'student_revoked', 'student_expired')",
            name="ck_ai_entitlement_events_action",
        ),
        CheckConstraint("length(trim(reason)) BETWEEN 1 AND 500", name="ck_ai_entitlement_events_reason"),
        Index("ix_ai_entitlement_events_user_created", "user_id", "created_at", "id"),
        Index("ix_ai_entitlement_events_actor_created", "actor_user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    previous_plan: Mapped[str] = mapped_column(String(16), nullable=False)
    new_plan: Mapped[str] = mapped_column(String(16), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(16), nullable=False)
    new_status: Mapped[str] = mapped_column(String(16), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AiApiKey(Base):
    """Hash-only, user-scoped developer key. The plaintext is never persisted."""

    __tablename__ = "ai_api_keys"
    __table_args__ = (
        UniqueConstraint("key_hash", name="uq_ai_api_keys_hash"),
        Index("uq_ai_api_keys_one_active_user", "user_id", unique=True, postgresql_where=text("revoked_at IS NULL"), sqlite_where=text("revoked_at IS NULL")),
        Index("ix_ai_api_keys_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AiApiKeyEvent(Base):
    """Audit metadata for key lifecycle actions; never includes key material."""

    __tablename__ = "ai_api_key_events"
    __table_args__ = (
        CheckConstraint("action IN ('created', 'rotated', 'revoked')", name="ck_ai_api_key_events_action"),
        Index("ix_ai_api_key_events_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    api_key_id: Mapped[int | None] = mapped_column(ForeignKey("ai_api_keys.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AiUsageReservation(Base):
    """Short-lived distributed concurrency slot, released after inference."""

    __tablename__ = "ai_usage_reservations"
    __table_args__ = (
        UniqueConstraint("request_id", name="uq_ai_usage_reservations_request"),
        Index("ix_ai_usage_reservations_user_expiry", "user_id", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AiUsageEvent(Base):
    """Privacy-preserving inference metering; no prompts, responses or secrets."""

    __tablename__ = "ai_usage_events"
    __table_args__ = (
        UniqueConstraint("request_id", name="uq_ai_usage_events_request"),
        CheckConstraint("status IN ('succeeded', 'failed')", name="ck_ai_usage_events_status"),
        CheckConstraint("input_tokens_estimated >= 0 AND output_tokens_estimated >= 0 AND latency_ms >= 0", name="ck_ai_usage_events_nonnegative_metrics"),
        Index("ix_ai_usage_events_user_created", "user_id", "created_at", "id"),
        Index("ix_ai_usage_events_user_status_created", "user_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    input_tokens_estimated: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens_estimated: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AiRateLimitEvent(Base):
    """Minute-aggregated per-user throttles, without request data."""

    __tablename__ = "ai_rate_limit_events"
    __table_args__ = (
        CheckConstraint("category IN ('rate', 'daily', 'monthly', 'concurrency')", name="ck_ai_rate_limit_events_category"),
        CheckConstraint("event_count > 0", name="ck_ai_rate_limit_events_positive_count"),
        UniqueConstraint("user_id", "category", "minute_bucket", name="uq_ai_rate_limit_events_bucket"),
        Index("ix_ai_rate_limit_events_user_bucket", "user_id", "minute_bucket"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    minute_bucket: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
