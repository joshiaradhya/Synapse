"""Encrypted PostgreSQL-backed OAuthStore for the official MCP SDK v2 OAuthApp."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import anyio
from cryptography.fernet import Fernet, InvalidToken
from mcp.client.oauth import StoreKey
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.models.mcp import MCPOAuthStoreEntry


class SqlAlchemyMcpOAuthStore:
    """Implements the SDK's atomic get/compare-and-set store contract.

    Values stay encrypted in PostgreSQL; all application instances must share
    the configured Fernet key. No cache is used because OAuthStore requires
    reads to observe the latest committed value.
    """

    def __init__(self, sessions: sessionmaker, encryption_key: str):
        self._sessions = sessions
        self._fernet = Fernet(encryption_key.encode("ascii"))

    async def get(self, key: StoreKey, /) -> str | None:
        return await anyio.to_thread.run_sync(self._get, str(key))

    async def compare_and_set(
        self, key: StoreKey, expected: str | None, value: str | None, ttl: int | None, /
    ) -> bool:
        return await anyio.to_thread.run_sync(self._compare_and_set, str(key), expected, value, ttl)

    def _decode(self, row: MCPOAuthStoreEntry | None, now: datetime) -> str | None:
        expiry = row.expires_at if row is not None else None
        if expiry is not None and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if row is None or (expiry is not None and expiry <= now):
            return None
        try:
            return self._fernet.decrypt(row.encrypted_value.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError, ValueError):
            return None

    def _get(self, key: str) -> str | None:
        now = datetime.now(timezone.utc)
        with self._sessions() as db:
            return self._decode(db.get(MCPOAuthStoreEntry, key), now)

    def _compare_and_set(self, key: str, expected: str | None, value: str | None, ttl: int | None) -> bool:
        now = datetime.now(timezone.utc)
        if value is not None and len(value.encode("utf-8")) > 64_000:
            return False
        try:
            with self._sessions.begin() as db:
                # Opportunistically prune expired PKCE/pending OAuth entries.
                # Keep the current key so its expired row can be safely
                # overwritten by a compare-and-set with expected=None.
                db.execute(delete(MCPOAuthStoreEntry).where(
                    MCPOAuthStoreEntry.key != key,
                    MCPOAuthStoreEntry.expires_at.is_not(None),
                    MCPOAuthStoreEntry.expires_at <= now,
                ))
                row = db.scalar(
                    select(MCPOAuthStoreEntry)
                    .where(MCPOAuthStoreEntry.key == key)
                    .with_for_update()
                )
                if self._decode(row, now) != expected:
                    return False
                if value is None:
                    if row is not None:
                        db.delete(row)
                    return True
                encrypted = self._fernet.encrypt(value.encode("utf-8")).decode("ascii")
                expires_at = now + timedelta(seconds=ttl) if ttl is not None else None
                if row is None:
                    db.add(MCPOAuthStoreEntry(key=key, encrypted_value=encrypted, expires_at=expires_at))
                else:
                    row.encrypted_value = encrypted
                    row.expires_at = expires_at
            return True
        except IntegrityError:
            # Concurrent first writers: the unique primary key chooses one.
            return False
