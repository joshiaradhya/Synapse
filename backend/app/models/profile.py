from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, LargeBinary, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class UserProfile(Base):
    """User-owned profile details and bounded avatar data."""

    __tablename__ = "user_profiles"
    __table_args__ = (
        UniqueConstraint("username", name="uq_user_profiles_username"),
        CheckConstraint("date_format IN ('locale', 'mdy', 'dmy', 'ymd')", name="ck_user_profiles_date_format"),
        CheckConstraint("time_format IN ('12h', '24h')", name="ck_user_profiles_time_format"),
        CheckConstraint("username IS NULL OR (username = lower(username) AND length(username) BETWEEN 3 AND 32)", name="ck_user_profiles_username_format"),
        CheckConstraint(
            "(avatar_data IS NULL AND avatar_media_type IS NULL AND avatar_updated_at IS NULL) OR "
            "(avatar_data IS NOT NULL AND avatar_media_type IN ('image/png', 'image/jpeg', 'image/webp') AND avatar_updated_at IS NOT NULL)",
            name="ck_user_profiles_avatar_pair",
        ),
        CheckConstraint("avatar_data IS NULL OR length(avatar_data) <= 2097152", name="ck_user_profiles_avatar_size"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_user_profiles_user_id_users", ondelete="CASCADE"),
        primary_key=True,
    )
    username: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bio: Mapped[str | None] = mapped_column(String(500), nullable=True)
    language_code: Mapped[str] = mapped_column(String(16), default="en", server_default="en", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC", nullable=False)
    country_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    date_format: Mapped[str] = mapped_column(String(8), default="locale", server_default="locale", nullable=False)
    time_format: Mapped[str] = mapped_column(String(4), default="24h", server_default="24h", nullable=False)
    avatar_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    avatar_media_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    avatar_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
