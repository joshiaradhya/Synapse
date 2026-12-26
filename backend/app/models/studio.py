from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base

CanvasJSON = JSON().with_variant(JSONB(), "postgresql")


class StudioWorkspace(Base):
    __tablename__ = "studio_workspaces"
    __table_args__ = (
        CheckConstraint(
            "template IN ('blank', 'flowchart', 'mind_map', 'architecture', 'process')",
            name="ck_studio_workspaces_template",
        ),
        CheckConstraint(
            "version >= 1",
            name="ck_studio_workspaces_version_positive",
        ),
        Index("ix_studio_workspaces_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_studio_workspaces_user_id_users"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    template: Mapped[str] = mapped_column(
        String(30),
        default="blank",
        server_default="blank",
        nullable=False,
    )
    version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
    )
    canvas_data: Mapped[dict] = mapped_column(
        CanvasJSON,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
