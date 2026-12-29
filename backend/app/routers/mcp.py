from __future__ import annotations

from collections.abc import Mapping
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from mcp.client.oauth import AuthorizationFailedError, AuthorizationRequiredError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models.mcp import MCPConnection, MCPToolApproval, MCPToolExecution, MCPToolGrant
from backend.app.models.user import User
from backend.app.schemas.mcp import MCPConnectionCreate, MCPToolGrantUpdate
from backend.app.security import current_session_id, get_current_user, oauth2_scheme
from backend.app.services.mcp_client import MCPClientSession, MCPConnectionError, validate_server_url
from backend.app.services.mcp_oauth import get_mcp_oauth_app
from backend.app.services.mcp_tool_approval import erased_approval_payload

router = APIRouter(prefix="/integrations/mcp", tags=["MCP connections"])


def _oauth_app():
    try:
        return get_mcp_oauth_app()
    except (RuntimeError, ValueError):
        raise HTTPException(status_code=503, detail="MCP credential protection is not configured") from None


def _owned_connection(db: Session, *, connection_id: int, user_id: int) -> MCPConnection:
    connection = db.scalar(select(MCPConnection).where(
        MCPConnection.id == connection_id,
        MCPConnection.user_id == user_id,
    ))
    if connection is None:
        raise HTTPException(status_code=404, detail="MCP connection not found")
    return connection


@router.get("/connections")
def list_connections(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.scalars(select(MCPConnection).where(
        MCPConnection.user_id == current_user.id,
    ).order_by(MCPConnection.created_at.desc(), MCPConnection.id.desc())).all()
    return [{
        "id": row.id,
        "name": row.name,
        "server_url": row.server_url,
        "status": row.status,
        "created_at": row.created_at.isoformat(),
    } for row in rows]


@router.post("/connections", status_code=202)
async def create_connection(
    payload: MCPConnectionCreate,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        server_url = validate_server_url(payload.server_url, allowed_hosts=settings.mcp_allowed_host_set)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    session_id = current_session_id(token)
    if not session_id:
        raise HTTPException(status_code=409, detail="A current revocable sign-in session is required to connect MCP")
    if not settings.mcp_credential_encryption_key:
        raise HTTPException(status_code=503, detail="MCP credential protection is not configured")

    existing = db.scalar(select(MCPConnection).where(
        MCPConnection.user_id == current_user.id,
        MCPConnection.server_url == server_url,
    ).with_for_update())
    if existing and existing.status in {"pending", "connected"}:
        raise HTTPException(status_code=409, detail="This MCP server is already connected to your account")
    if existing:
        connection = existing
        connection.name = payload.name
        connection.status = "pending"
    else:
        connection = MCPConnection(user_id=current_user.id, name=payload.name, server_url=server_url, status="pending")
        db.add(connection)
    try:
        db.commit()
        db.refresh(connection)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This MCP server is already registered for your account") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="MCP connection could not be saved") from None
    try:
        auth = _oauth_app().auth(server_url, user_id=str(current_user.id))
        authorization = await auth.start_authorization(
            session_id=session_id,
            data={"connection_id": connection.id},
        )
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        connection.status = "error"
        db.commit()
        # Do not forward SDK/provider error content; OAuth discovery is external.
        raise HTTPException(status_code=503, detail="MCP authorization could not be started") from None
    return {
        "id": connection.id,
        "name": connection.name,
        "server_url": connection.server_url,
        "status": "pending",
        "created_at": connection.created_at.isoformat(),
        "authorization_url": authorization.url,
    }


@router.get("/oauth/{issuer_hash}/callback")
async def finish_oauth(
    issuer_hash: str,
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    del issuer_hash  # The SDK validates the issuer hash embedded in its callback URL/state.
    session_id = current_session_id(token)
    if not session_id:
        raise HTTPException(status_code=401, detail="The sign-in session required to finish authorization is unavailable")
    if len(request.url.query) > 8192:
        raise HTTPException(status_code=400, detail="MCP authorization callback is invalid")
    origin = settings.frontend_origin or "http://127.0.0.1:3000"
    callback_url = (
        f"{origin.rstrip('/')}/api/ext/integrations/mcp/oauth/{request.path_params['issuer_hash']}/callback"
        + (f"?{request.url.query}" if request.url.query else "")
    )
    try:
        result = await _oauth_app().finish_authorization(
            callback_url,
            user_id=str(current_user.id),
            session_id=session_id,
        )
    except AuthorizationFailedError:
        raise HTTPException(status_code=400, detail="MCP authorization was not completed") from None
    except Exception:
        raise HTTPException(status_code=400, detail="MCP authorization callback is invalid or expired") from None

    connection_id = result.data.get("connection_id") if isinstance(result.data, Mapping) else None
    if not isinstance(connection_id, int):
        raise HTTPException(status_code=400, detail="MCP authorization could not be linked to a connection")
    connection = db.scalar(select(MCPConnection).where(
        MCPConnection.id == connection_id,
        MCPConnection.user_id == current_user.id,
        MCPConnection.server_url == result.server_url,
    ).with_for_update())
    if connection is None:
        raise HTTPException(status_code=404, detail="MCP connection not found")
    if connection.status != "pending":
        # A disconnect may race OAuth callback completion. Never let a stale
        # callback reactivate a connection after local credentials were
        # revoked; also remove any tokens the SDK just persisted for this flow.
        try:
            await _oauth_app().auth(connection.server_url, user_id=str(current_user.id)).delete_tokens(revoke=True)
        except Exception:
            db.rollback()
            raise HTTPException(status_code=503, detail="The MCP connection state changed during authorization") from None
        raise HTTPException(status_code=409, detail="This MCP connection is no longer awaiting authorization")
    connection.status = "connected"
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="MCP authorization could not be saved") from None
    return JSONResponse(
        {"status": "connected", "detail": "Return to Synapse to review discovered tools and permissions."},
        headers={"Cache-Control": "no-store"},
    )


@router.get("/connections/{connection_id}/tools")
async def discover_connection_tools(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    connection = db.scalar(select(MCPConnection).where(
        MCPConnection.id == connection_id,
        MCPConnection.user_id == current_user.id,
    ))
    if connection is None:
        raise HTTPException(status_code=404, detail="MCP connection not found")
    if connection.status != "connected":
        raise HTTPException(status_code=409, detail="MCP connection is not active")
    oauth = _oauth_app()
    auth = oauth.auth(connection.server_url, user_id=str(current_user.id))
    try:
        async with await MCPClientSession.connect_http(
            connection.server_url,
            allowed_hosts=settings.mcp_allowed_host_set,
            auth=auth,
        ) as client:
            tools = await client.list_tools()
    except AuthorizationRequiredError:
        raise HTTPException(status_code=409, detail="MCP authorization is required or expired") from None
    except MCPConnectionError:
        raise HTTPException(status_code=503, detail="MCP tool discovery is temporarily unavailable") from None
    except Exception:
        raise HTTPException(status_code=503, detail="MCP tool discovery is temporarily unavailable") from None
    grants = db.scalars(select(MCPToolGrant).where(
        MCPToolGrant.user_id == current_user.id,
        MCPToolGrant.connection_id == connection.id,
    )).all()
    by_name = {row.tool_name: row for row in grants}
    return [{
        "name": tool.name,
        "description": tool.description,
        "input_schema": tool.input_schema,
        "policy": by_name[tool.name].policy if tool.name in by_name else "deny",
        "approval_required": by_name[tool.name].approval_required if tool.name in by_name else True,
    } for tool in tools]


@router.get("/connections/{connection_id}/capabilities")
async def discover_connection_capabilities(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Discover resource/prompt metadata without reading or invoking them."""
    connection = db.scalar(select(MCPConnection).where(
        MCPConnection.id == connection_id,
        MCPConnection.user_id == current_user.id,
    ))
    if connection is None:
        raise HTTPException(status_code=404, detail="MCP connection not found")
    if connection.status != "connected":
        raise HTTPException(status_code=409, detail="MCP connection is not active")
    try:
        async with await MCPClientSession.connect_http(
            connection.server_url,
            allowed_hosts=settings.mcp_allowed_host_set,
            auth=_oauth_app().auth(connection.server_url, user_id=str(current_user.id)),
        ) as client:
            resources = await client.list_resources()
            prompts = await client.list_prompts()
    except AuthorizationRequiredError:
        raise HTTPException(status_code=409, detail="MCP authorization is required or expired") from None
    except MCPConnectionError:
        raise HTTPException(status_code=503, detail="MCP capability discovery is temporarily unavailable") from None
    except Exception:
        raise HTTPException(status_code=503, detail="MCP capability discovery is temporarily unavailable") from None
    return {"resources": resources, "prompts": prompts}


@router.get("/connections/{connection_id}/executions")
def list_connection_tool_executions(
    connection_id: int,
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    connection = _owned_connection(db, connection_id=connection_id, user_id=current_user.id)
    rows = db.scalars(select(MCPToolExecution).where(
        MCPToolExecution.user_id == current_user.id,
        MCPToolExecution.connection_id == connection.id,
    ).order_by(MCPToolExecution.started_at.desc(), MCPToolExecution.id.desc()).limit(limit)).all()
    return [{
        "id": row.id,
        "tool_name": row.tool_name,
        "status": row.status,
        "error_category": row.error_category,
        "started_at": row.started_at.isoformat(),
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    } for row in rows]


@router.put("/connections/{connection_id}/tools/{tool_name}/permission")
async def update_tool_permission(
    connection_id: int,
    tool_name: str,
    payload: MCPToolGrantUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    connection = db.scalar(select(MCPConnection).where(
        MCPConnection.id == connection_id,
        MCPConnection.user_id == current_user.id,
    ))
    if connection is None:
        raise HTTPException(status_code=404, detail="MCP connection not found")
    if connection.status != "connected":
        raise HTTPException(status_code=409, detail="MCP connection is not active")
    server_url = connection.server_url
    auth = _oauth_app().auth(connection.server_url, user_id=str(current_user.id))
    try:
        async with await MCPClientSession.connect_http(
            connection.server_url,
            allowed_hosts=settings.mcp_allowed_host_set,
            auth=auth,
        ) as client:
            tools = await client.list_tools()
    except Exception:
        raise HTTPException(status_code=503, detail="MCP tool permissions could not be checked") from None
    if tool_name not in {tool.name for tool in tools}:
        raise HTTPException(status_code=404, detail="MCP tool not found")
    connection = db.scalar(
        select(MCPConnection)
        .where(
            MCPConnection.id == connection_id,
            MCPConnection.user_id == current_user.id,
        )
        .execution_options(populate_existing=True)
        .with_for_update()
    )
    if connection is None:
        raise HTTPException(status_code=404, detail="MCP connection not found")
    if connection.status != "connected" or connection.server_url != server_url:
        raise HTTPException(status_code=409, detail="MCP connection changed during tool discovery")
    grant = db.scalar(select(MCPToolGrant).where(
        MCPToolGrant.user_id == current_user.id,
        MCPToolGrant.connection_id == connection.id,
        MCPToolGrant.tool_name == tool_name,
    ))
    if grant is None:
        grant = MCPToolGrant(user_id=current_user.id, connection_id=connection.id, tool_name=tool_name)
        db.add(grant)
    grant.policy = "allow" if payload.allow else "deny"
    grant.approval_required = payload.approval_required
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="MCP permission could not be saved") from None
    return {"name": tool_name, "policy": grant.policy, "approval_required": grant.approval_required}


@router.delete("/connections/{connection_id}")
async def disconnect_connection(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    connection = db.scalar(select(MCPConnection).where(
        MCPConnection.id == connection_id,
        MCPConnection.user_id == current_user.id,
    ).with_for_update())
    if connection is None:
        raise HTTPException(status_code=404, detail="MCP connection not found")
    if db.scalar(select(MCPToolApproval.id).where(
        MCPToolApproval.connection_id == connection.id,
        MCPToolApproval.user_id == current_user.id,
        MCPToolApproval.status == "running",
    ).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="An approved MCP action is currently running")
    try:
        provider_revoked = await _oauth_app().auth(
            connection.server_url, user_id=str(current_user.id),
        ).delete_tokens(revoke=True)
    except Exception:
        # Keep the connection row when the SDK store cannot delete its local
        # encrypted tokens. The SDK reports ordinary provider revocation
        # failures as a false result after deleting local token state.
        raise HTTPException(status_code=503, detail="The MCP connection could not be safely disconnected") from None
    connection.status = "disconnected"
    for grant in db.scalars(select(MCPToolGrant).where(
        MCPToolGrant.connection_id == connection.id,
        MCPToolGrant.user_id == current_user.id,
    ).with_for_update()).all():
        grant.policy = "deny"
    for approval in db.scalars(select(MCPToolApproval).where(
        MCPToolApproval.connection_id == connection.id,
        MCPToolApproval.user_id == current_user.id,
        MCPToolApproval.status == "pending",
    ).with_for_update()).all():
        approval.status = "denied"
        approval.encrypted_arguments = erased_approval_payload()
    db.commit()
    return {
        "status": "disconnected",
        "provider_revocation": "confirmed" if provider_revoked else "unconfirmed",
    }
