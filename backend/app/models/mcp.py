from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class MCPConnection(Base):
    """User-owned MCP endpoint; SDK OAuth credentials live in the encrypted OAuth store."""

    __tablename__ = "mcp_connections"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_mcp_connections_id_user_id"),
        UniqueConstraint("user_id", "server_url", name="uq_mcp_connections_user_server"),
        CheckConstraint("status IN ('pending', 'connected', 'disconnected', 'error')", name="ck_mcp_connections_status"),
        Index("ix_mcp_connections_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_mcp_connections_user_id_users", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    server_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class MCPToolGrant(Base):
    """Per-user, per-connection allowlist; newly discovered tools are denied."""

    __tablename__ = "mcp_tool_grants"
    __table_args__ = (
        UniqueConstraint("user_id", "connection_id", "tool_name", name="uq_mcp_tool_grants_scope"),
        ForeignKeyConstraint(
            ["connection_id", "user_id"], ["mcp_connections.id", "mcp_connections.user_id"],
            name="fk_mcp_tool_grants_connection_owner", ondelete="CASCADE",
        ),
        CheckConstraint("policy IN ('allow', 'deny')", name="ck_mcp_tool_grants_policy"),
        Index("ix_mcp_tool_grants_user_connection", "user_id", "connection_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    connection_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    policy: Mapped[str] = mapped_column(String(12), default="deny", server_default="deny", nullable=False)
    approval_required: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class MCPToolApproval(Base):
    """Short-lived, encrypted user approval for exact model-proposed arguments."""

    __tablename__ = "mcp_tool_approvals"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_mcp_tool_approvals_id_user_id"),
        ForeignKeyConstraint(
            ["connection_id", "user_id"], ["mcp_connections.id", "mcp_connections.user_id"],
            name="fk_mcp_tool_approvals_connection_owner", ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('pending', 'running', 'completed', 'failed', 'expired', 'denied')", name="ck_mcp_tool_approvals_status"),
        Index("ix_mcp_tool_approvals_user_status_expiry", "user_id", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    connection_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    encrypted_arguments: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MCPToolExecution(Base):
    """Privacy-minimal audit of external calls; arguments/results are not retained."""

    __tablename__ = "mcp_tool_executions"
    __table_args__ = (
        UniqueConstraint("approval_id", name="uq_mcp_tool_executions_approval"),
        ForeignKeyConstraint(
            ["approval_id", "user_id"], ["mcp_tool_approvals.id", "mcp_tool_approvals.user_id"],
            name="fk_mcp_tool_executions_approval_owner", ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["connection_id", "user_id"], ["mcp_connections.id", "mcp_connections.user_id"],
            name="fk_mcp_tool_executions_connection_owner", ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('completed', 'failed')", name="ck_mcp_tool_executions_status"),
        Index("ix_mcp_tool_executions_user_started", "user_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    connection_id: Mapped[int] = mapped_column(Integer, nullable=False)
    approval_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MCPOAuthStoreEntry(Base):
    """Encrypted SDK OAuthApp state shared by application instances."""

    __tablename__ = "mcp_oauth_store_entries"
    __table_args__ = (
        Index("ix_mcp_oauth_store_expiry", "expires_at"),
    )

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    encrypted_value: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
