from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class LoginAttemptBucket(Base):
    """Hashed, cross-instance login failure counters with bounded expiry."""

    __tablename__ = "login_attempt_buckets"
    __table_args__ = (
        CheckConstraint("failure_count >= 1", name="ck_login_attempt_buckets_failure_positive"),
        Index("ix_login_attempt_buckets_updated_at", "updated_at"),
    )

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
