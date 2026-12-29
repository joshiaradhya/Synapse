from functools import lru_cache

import httpx2
from mcp.client.oauth import OAuthApp

from backend.app.config import settings
from backend.app.database import SessionLocal
from backend.app.services.mcp_oauth_store import SqlAlchemyMcpOAuthStore


@lru_cache(maxsize=1)
def get_mcp_oauth_app() -> OAuthApp:
    key = settings.mcp_credential_encryption_key
    if not key:
        raise RuntimeError("MCP OAuth encryption is not configured")
    if settings.environment == "production" and not settings.frontend_origin:
        raise RuntimeError("The production frontend origin is required for MCP OAuth")
    origin = settings.frontend_origin or "http://127.0.0.1:3000"
    redirect_uri = f"{origin.rstrip('/')}/api/ext/integrations/mcp/oauth/{{issuer_hash}}/callback"

    def oauth_http_client() -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            proxy=settings.mcp_egress_proxy_url,
            follow_redirects=False,
            trust_env=False,
            timeout=httpx2.Timeout(30.0, read=60.0),
        )

    return OAuthApp(
        "Synapse",
        store=SqlAlchemyMcpOAuthStore(SessionLocal, key),
        redirect_uri=redirect_uri,
        http_client_factory=oauth_http_client,
    )
