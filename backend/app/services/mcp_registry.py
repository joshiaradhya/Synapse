"""Read-only discovery adapter for the official MCP Registry.

Registry metadata is untrusted descriptive input. Discovery never installs,
launches, connects to, or invokes a server.
"""

from dataclasses import dataclass
import json
from typing import Any
from urllib.parse import urljoin

import httpx


REGISTRY_BASE_URL = "https://registry.modelcontextprotocol.io/"
MAX_RESPONSE_BYTES = 2_000_000


class RegistryUnavailable(Exception):
    pass


@dataclass(frozen=True)
class RegistryPage:
    items: list[dict[str, Any]]
    next_cursor: str | None


def _bounded_text(value: Any, limit: int) -> str | None:
    return value[:limit] if isinstance(value, str) else None


def _public_listing(entry: Any) -> dict[str, Any] | None:
    if not isinstance(entry, dict):
        return None
    server = entry.get("server")
    raw_metadata = entry.get("_meta")
    metadata = raw_metadata.get("io.modelcontextprotocol.registry/official", {}) if isinstance(raw_metadata, dict) else {}
    if not isinstance(server, dict) or not isinstance(metadata, dict):
        return None
    name = _bounded_text(server.get("name"), 200)
    version = _bounded_text(server.get("version"), 80)
    if not name or not version:
        return None
    packages = server.get("packages") if isinstance(server.get("packages"), list) else []
    remotes = server.get("remotes") if isinstance(server.get("remotes"), list) else []
    declared_categories = server.get("categories") if isinstance(server.get("categories"), list) else []
    categories = sorted({item.strip()[:60] for item in declared_categories[:12] if isinstance(item, str) and item.strip()})
    return {
        "name": name,
        "version": version,
        "description": _bounded_text(server.get("description"), 2000) or "No description provided.",
        "status": _bounded_text(metadata.get("status"), 32) or "unknown",
        "is_latest": metadata.get("isLatest") is True,
        "categories": categories or ["Unclassified"],
        "package_types": sorted({
            package["registryType"][:64] for package in packages[:100]
            if isinstance(package, dict) and isinstance(package.get("registryType"), str)
        })[:12],
        "transports": sorted({
            remote["type"][:64] for remote in remotes[:100]
            if isinstance(remote, dict) and isinstance(remote.get("type"), str)
        })[:12],
        "registry_source": "official_mcp_registry",
        "trust_status": "registry_published_unverified",
        "connected": False,
        "install_supported": False,
    }


def discover_servers(*, search: str | None, cursor: str | None, limit: int = 20) -> RegistryPage:
    """Fetch one bounded page; cursor is passed through as an opaque value."""
    if not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")
    if search is not None and len(search.strip()) < 3:
        raise ValueError("search must contain at least three characters")
    params: dict[str, str | int] = {"limit": limit, "version": "latest"}
    if search:
        params["search"] = search.strip()
    if cursor:
        if len(cursor) > 2048:
            raise ValueError("cursor is too long")
        params["cursor"] = cursor
    endpoint = urljoin(REGISTRY_BASE_URL, "v0.1/servers")
    try:
        with httpx.stream("GET", endpoint, params=params, timeout=8.0, follow_redirects=False) as response:
            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise RegistryUnavailable("Registry response exceeded the size limit")
            payload = json.loads(body)
    except (httpx.HTTPError, ValueError) as exc:
        raise RegistryUnavailable("Registry discovery is unavailable") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("servers"), list):
        raise RegistryUnavailable("Registry response format was unexpected")
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    next_cursor = metadata.get("nextCursor")
    if next_cursor is not None and not isinstance(next_cursor, str):
        next_cursor = None
    items = [item for entry in payload["servers"] if (item := _public_listing(entry)) is not None]
    return RegistryPage(items=items, next_cursor=next_cursor)
