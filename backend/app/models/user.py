from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.models.base import Base
from backend.app.services.email_identity import ASCII_EDGE_WHITESPACE
from backend.app.models.memory import Memory

class User(Base):

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )

    # Contract: lowercase and trim ASCII space, tab, LF, CR, FF and VT.
    # The same character set is used by the API normalizer and migration.
    __table_args__ = (
        Index(
            "uq_users_normalized_email",
            func.lower(func.btrim(email, ASCII_EDGE_WHITESPACE)),
            unique=True,
        ),
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    google_sub: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        unique=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    memories = relationship(
        "Memory",
        back_populates="user"
    )
