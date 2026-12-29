from __future__ import annotations

from datetime import datetime, timedelta, timezone

import anyio
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import select

from backend.app.config import settings
from backend.app.models.mcp import MCPConnection, MCPToolApproval, MCPToolGrant
from backend.app.models.user import User
from backend.app.services.mcp_client import MCPToolDefinition
from backend.app.services.mcp_tool_approval import encrypt_arguments

pytestmark = pytest.mark.postgres


def test_approval_is_single_use_under_concurrent_postgres_requests(pg_session_factory, monkeypatch):
    from backend.app.routers import ai as ai_router, mcp as mcp_router

    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "mcp_credential_encryption_key", key)
    monkeypatch.setattr(settings, "mcp_allowed_hosts", "mcp.test")

    setup = pg_session_factory()
    try:
        user = User(email="mcp-approval-owner@example.com", password_hash="test-hash")
        setup.add(user)
        setup.flush()
        connection = MCPConnection(
            user_id=user.id, name="Local MCP", server_url="https://mcp.test/mcp", status="connected",
        )
        setup.add(connection)
        setup.flush()
        grant = MCPToolGrant(
            user_id=user.id, connection_id=connection.id, tool_name="lookup", policy="allow",
            approval_required=True,
        )
        approval = MCPToolApproval(
            user_id=user.id,
            connection_id=connection.id,
            tool_name="lookup",
            encrypted_arguments=encrypt_arguments({"query": "assignment"}),
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        setup.add_all([grant, approval])
        setup.commit()
        approval_id, user_id, connection_id = approval.id, user.id, connection.id
    finally:
        setup.rollback()
        setup.close()

    started = anyio.Event()
    finish = anyio.Event()
    calls = []
    definition = MCPToolDefinition(
        name="lookup", description="Find a record", input_schema={
            "type": "object", "properties": {"query": {"type": "string"}},
            "required": ["query"], "additionalProperties": False,
        },
    )

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def list_tools(self):
            return [definition]

        async def call_tool(self, name, arguments, *, definition):
            calls.append((name, arguments))
            started.set()
            await finish.wait()
            return {"is_error": False, "content": "ok"}

    class FakeMCPClientSession:
        @classmethod
        async def connect_http(cls, *args, **kwargs):
            return FakeSession()

    class FakeOAuth:
        def auth(self, *args, **kwargs):
            return object()

    monkeypatch.setattr(ai_router, "MCPClientSession", FakeMCPClientSession)
    monkeypatch.setattr(ai_router, "get_mcp_oauth_app", lambda: FakeOAuth())
    first_db = pg_session_factory()
    second_db = None
    try:
        second_db = pg_session_factory()
        first_user = first_db.get(User, user_id)

        async def run():
            first_result = []

            async def run_first():
                first_result.append(await ai_router.approve_mcp_tool(approval_id, first_db, first_user))

            async with anyio.create_task_group() as group:
                group.start_soon(run_first)
                try:
                    await started.wait()
                    try:
                        with pytest.raises(HTTPException) as conflict:
                            await ai_router.approve_mcp_tool(approval_id, second_db, first_user)
                        assert conflict.value.status_code == 409
                    finally:
                        # The endpoint raises before committing this expected
                        # conflict, so release its SELECT FOR UPDATE locks.
                        second_db.rollback()

                    try:
                        with pytest.raises(HTTPException) as disconnect_conflict:
                            await mcp_router.disconnect_connection(
                                connection_id, second_db, first_user,
                            )
                        assert disconnect_conflict.value.status_code == 409
                    finally:
                        second_db.rollback()
                finally:
                    # The MCP call is shielded from task-group cancellation. Always
                    # release it so failures above cannot strand the child task.
                    finish.set()

            assert first_result[0]["status"] == "completed"

        anyio.run(run)
        assert calls == [("lookup", {"query": "assignment"})]
        check = pg_session_factory()
        try:
            assert check.get(MCPToolApproval, approval_id).status == "completed"
        finally:
            check.rollback()
            check.close()
        try:
            with pytest.raises(HTTPException) as replay_conflict:
                anyio.run(ai_router.approve_mcp_tool, approval_id, second_db, first_user)
            assert replay_conflict.value.status_code == 409
        finally:
            if second_db is not None:
                second_db.rollback()
        assert calls == [("lookup", {"query": "assignment"})]
    finally:
        first_db.rollback()
        first_db.close()
        if second_db is not None:
            second_db.rollback()
            second_db.close()


def test_stale_approval_reconciliation_and_tool_failure_record_once_on_postgres(pg_session_factory):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4
    from backend.app.models.mcp import MCPToolExecution
    from backend.app.routers import ai as ai_router

    setup = pg_session_factory()
    try:
        user = User(email=f"{uuid4()}@example.com", password_hash="test-hash")
        setup.add(user)
        setup.flush()
        connection = MCPConnection(
            user_id=user.id, name="Stale MCP", server_url="https://mcp.test/mcp", status="connected",
        )
        setup.add(connection)
        setup.flush()
        started = datetime.now(timezone.utc) - timedelta(minutes=12)
        approval = MCPToolApproval(
            user_id=user.id,
            connection_id=connection.id,
            tool_name="lookup",
            encrypted_arguments="ciphertext",
            status="running",
            started_at=started,
            expires_at=started + timedelta(minutes=15),
        )
        setup.add(approval)
        setup.commit()
        user_id, approval_id = user.id, approval.id
    finally:
        setup.close()

    barrier = Barrier(2)

    def attempt_reconcile(_index: int) -> bool:
        db = pg_session_factory()
        try:
            user_row = db.get(User, user_id)
            barrier.wait(timeout=5)
            ai_router.reconcile_stale_mcp_approval(approval_id, db, user_row)
            return True
        except HTTPException as error:
            assert error.status_code == 409
            db.rollback()
            return False
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(attempt_reconcile, range(2))) == 1

    check = pg_session_factory()
    try:
        stored = check.get(MCPToolApproval, approval_id)
        assert stored.status == "failed"
        assert stored.encrypted_arguments == "ERASED"
        executions = check.scalars(
            select(MCPToolExecution).where(MCPToolExecution.approval_id == approval_id)
        ).all()
        assert len(executions) == 1
        assert executions[0].error_category == "outcome_unknown"
    finally:
        check.close()
