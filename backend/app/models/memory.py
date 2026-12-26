from datetime import datetime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.app.models.base import Base
from sqlalchemy import Integer, String, Text, DateTime, func, Boolean, text
from sqlalchemy import ForeignKey

class Memory(Base):

    __tablename__ = "memories"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    title: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "users.id",
            name="fk_memories_user_id_users"
        ),
        nullable=False
    )

    user = relationship(
        "User",
        back_populates="memories"
    )