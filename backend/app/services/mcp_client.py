"""MCP v2 client boundary used by server-side integrations.

The SDK owns protocol negotiation and transport framing. This module adds
Synapse endpoint policy, bounded metadata/result handling, and JSON Schema
validation before a model-proposed argument object reaches a remote tool.
"""

from __future__ import annotations

import json
import os
import re
from contextlib import AsyncExitStack
from dataclasses import dataclass
from ipaddress import ip_address
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool


class MCPConnectionError(RuntimeError):
    """A safe, user-facing MCP connection or tool error."""


_TOOL_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
_MAX_TOOL_SCHEMA_BYTES = 64_000
_MAX_RESULT_BYTES = 32_000


def validate_server_url(server_url: str, *, allowed_hosts: set[str]) -> str:
    """Validate an operator-allowlisted Streamable HTTP endpoint.

    User supplied endpoints are never accepted by hostname syntax alone. A
    deployment must configure exact hosts; loopback is only usable when it is
    explicitly allowlisted for local development and tests.
    """
    if not isinstance(server_url, str) or len(server_url) > 2048:
        raise ValueError("MCP server URL is invalid")
    try:
        parsed = urlsplit(server_url)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError:
        raise ValueError("MCP server URL is invalid") from None
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith("/")
        or host not in {entry.lower().rstrip(".") for entry in allowed_hosts}
    ):
        raise ValueError("MCP server URL must be an allowlisted HTTPS endpoint")
    if port not in (None, 443):
        raise ValueError("MCP server URL uses an unsupported port")
    try:
        address = ip_address(host)
    except ValueError:
        address = None
    if address is not None and (not address.is_global):
        raise ValueError("MCP server URL cannot target a private or local address")
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("MCP server URL cannot target a local host")
    return server_url


@dataclass(frozen=True)
class MCPToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]

    @classmethod
    def from_sdk(cls, tool: Tool) -> "MCPToolDefinition":
        if not _TOOL_NAME.fullmatch(tool.name) or tool.name in {".", ".."}:
            raise MCPConnectionError("The MCP server exposed an invalid tool name")
        schema = tool.input_schema
        try:
            encoded = json.dumps(schema, ensure_ascii=True, allow_nan=False)
            if len(encoded.encode("utf-8")) > _MAX_TOOL_SCHEMA_BYTES:
                raise MCPConnectionError("The MCP server exposed an oversized tool schema")
            if not isinstance(schema, dict) or _schema_contains_ref(schema):
                raise MCPConnectionError("The MCP server exposed a schema with external references")
            Draft202012Validator.check_schema(schema)
        except (TypeError, ValueError, SchemaError, RecursionError):
            raise MCPConnectionError("The MCP server exposed an invalid tool schema") from None
        description = " ".join((tool.description or "").split())[:500]
        return cls(name=tool.name, description=description, input_schema=schema)

    def validate_arguments(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object")
        try:
            encoded = json.dumps(arguments, ensure_ascii=True, allow_nan=False)
            if len(encoded.encode("utf-8")) > _MAX_TOOL_SCHEMA_BYTES:
                raise ValueError("Tool arguments exceed the supported size")
            Draft202012Validator(self.input_schema).validate(arguments)
        except ValidationError:
            raise ValueError("Tool arguments do not match the discovered schema") from None
        except (TypeError, ValueError, RecursionError):
            raise ValueError("Tool arguments are not valid bounded JSON") from None
        return arguments


def _bounded_server_text(value: str | None, *, maximum: int = 500) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise MCPConnectionError("The MCP server returned invalid capability metadata")
    return " ".join(value.split())[:maximum]


def serialize_tool_result(result: CallToolResult) -> dict[str, Any]:
    """Return bounded protocol output without logging or trusting its contents."""
    payload: dict[str, Any] = {"is_error": bool(result.is_error)}
    if result.structured_content is not None:
        payload["structured_content"] = result.structured_content
    text_parts = [block.text for block in result.content if getattr(block, "text", None)]
    if text_parts:
        payload["content"] = "\n".join(text_parts)
    try:
        encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        raise MCPConnectionError("The MCP server returned an unsupported result") from None
    if len(encoded.encode("utf-8")) > _MAX_RESULT_BYTES:
        raise MCPConnectionError("The MCP server returned an oversized result")
    return payload


def _schema_contains_ref(value: Any, depth: int = 0) -> bool:
    if depth > 64:
        raise MCPConnectionError("The MCP server exposed an excessively nested tool schema")
    if isinstance(value, dict):
        return "$ref" in value or any(_schema_contains_ref(item, depth + 1) for item in value.values())
    if isinstance(value, list):
        return any(_schema_contains_ref(item, depth + 1) for item in value)
    return False


class MCPClientSession:
    """One short-lived SDK session; never share it across users or credentials."""

    def __init__(self, client: Client, stack: AsyncExitStack):
        self._client = client
        self._stack = stack

    @classmethod
    async def connect_http(
        cls,
        server_url: str,
        *,
        allowed_hosts: set[str],
        auth: httpx2.Auth | None = None,
        http_client: httpx2.AsyncClient | None = None,
    ) -> "MCPClientSession":
        endpoint = validate_server_url(server_url, allowed_hosts=allowed_hosts)
        stack = AsyncExitStack()
        try:
            if http_client is None:
                from backend.app.config import settings
                http_client = await stack.enter_async_context(httpx2.AsyncClient(
                    auth=auth,
                    timeout=httpx2.Timeout(30.0, read=60.0),
                    follow_redirects=False,
                    proxy=settings.mcp_egress_proxy_url,
                    trust_env=False,
                ))
            transport = streamable_http_client(endpoint, http_client=http_client)
            client = Client(transport, read_timeout_seconds=60.0, validate_tool_results=True)
            await stack.enter_async_context(client)
            return cls(client, stack)
        except Exception:
            await stack.aclose()
            raise MCPConnectionError("The MCP server could not be connected") from None

    @classmethod
    async def connect_stdio(
        cls,
        profile_name: str,
    ) -> "MCPClientSession":
        # Users select a profile identifier only. Operators provide an absolute
        # sandbox wrapper and fixed process profiles; no request can supply a
        # command, argument, working directory, or environment variable.
        from backend.app.config import settings
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", profile_name):
            raise MCPConnectionError("STDIO profile is unavailable")
        try:
            profiles = json.loads(settings.mcp_stdio_profiles or "{}")
            wrapper_args = json.loads(settings.mcp_stdio_sandbox_args or "[]")
            wrapper = Path(settings.mcp_stdio_sandbox_command or "")
            profile = profiles.get(profile_name)
            if (
                not isinstance(profile, dict)
                or not wrapper.is_absolute()
                or not wrapper.is_file()
                or not os.access(wrapper, os.X_OK)
                or not isinstance(wrapper_args, list)
                or not wrapper_args
                or wrapper_args[-1] != "--"
                or not isinstance(profile.get("command"), str)
                or not Path(profile["command"]).is_absolute()
                or not isinstance(profile.get("cwd"), str)
                or not Path(profile["cwd"]).is_absolute()
                or not isinstance(profile.get("args", []), list)
                or any(not isinstance(item, str) or "\x00" in item for item in profile.get("args", []))
            ):
                raise ValueError
            parameters = StdioServerParameters(
                command=str(wrapper),
                args=[*wrapper_args, profile["command"], *profile.get("args", [])],
                cwd=profile["cwd"],
                env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            )
        except (ValueError, TypeError, json.JSONDecodeError):
            raise MCPConnectionError("STDIO requires a valid operator sandbox profile") from None
        stack = AsyncExitStack()
        try:
            client = Client(parameters, read_timeout_seconds=60.0, validate_tool_results=True)
            await stack.enter_async_context(client)
            return cls(client, stack)
        except Exception:
            await stack.aclose()
            raise MCPConnectionError("The MCP process could not be started safely") from None

    async def list_tools(self) -> list[MCPToolDefinition]:
        try:
            result = await self._client.list_tools()
            if len(result.tools) > 64:
                raise MCPConnectionError("The MCP server exposed too many tools")
            definitions = [MCPToolDefinition.from_sdk(tool) for tool in result.tools]
            total_size = sum(len(json.dumps(item.input_schema).encode("utf-8")) for item in definitions)
            if total_size > 256_000:
                raise MCPConnectionError("The MCP server exposed oversized tool metadata")
            return definitions
        except MCPConnectionError:
            raise
        except Exception:
            raise MCPConnectionError("MCP tool discovery failed") from None

    async def list_resources(self) -> list[dict[str, Any]]:
        """Return bounded resource metadata only; resource contents are not read."""
        try:
            result = await self._client.list_resources()
            if len(result.resources) > 64:
                raise MCPConnectionError("The MCP server exposed too many resources")
            resources = []
            for resource in result.resources:
                name = _bounded_server_text(resource.name, maximum=128)
                if not name:
                    raise MCPConnectionError("The MCP server exposed invalid resource metadata")
                resources.append({
                    "name": name,
                    "description": _bounded_server_text(resource.description),
                    "mime_type": _bounded_server_text(resource.mime_type, maximum=128),
                })
            if sum(len(json.dumps(item).encode("utf-8")) for item in resources) > 128_000:
                raise MCPConnectionError("The MCP server exposed oversized resource metadata")
            return resources
        except MCPConnectionError:
            raise
        except Exception:
            raise MCPConnectionError("MCP resource discovery failed") from None

    async def list_prompts(self) -> list[dict[str, Any]]:
        """Return bounded prompt metadata; prompts are never invoked here."""
        try:
            result = await self._client.list_prompts()
            if len(result.prompts) > 64:
                raise MCPConnectionError("The MCP server exposed too many prompts")
            prompts = []
            for prompt in result.prompts:
                if not _TOOL_NAME.fullmatch(prompt.name):
                    raise MCPConnectionError("The MCP server exposed invalid prompt metadata")
                arguments = []
                for argument in prompt.arguments or []:
                    if not _TOOL_NAME.fullmatch(argument.name):
                        raise MCPConnectionError("The MCP server exposed invalid prompt metadata")
                    arguments.append({
                        "name": argument.name,
                        "description": _bounded_server_text(argument.description),
                        "required": bool(argument.required),
                    })
                prompts.append({
                    "name": prompt.name,
                    "description": _bounded_server_text(prompt.description),
                    "arguments": arguments[:64],
                })
            if sum(len(json.dumps(item).encode("utf-8")) for item in prompts) > 128_000:
                raise MCPConnectionError("The MCP server exposed oversized prompt metadata")
            return prompts
        except MCPConnectionError:
            raise
        except Exception:
            raise MCPConnectionError("MCP prompt discovery failed") from None

    async def call_tool(self, name: str, arguments: dict[str, Any], *, definition: MCPToolDefinition) -> dict[str, Any]:
        if name != definition.name:
            raise ValueError("Tool name does not match the authorized definition")
        validated = definition.validate_arguments(arguments)
        try:
            result = await self._client.call_tool(name, validated, read_timeout_seconds=60.0)
            return serialize_tool_result(result)
        except MCPConnectionError:
            raise
        except Exception:
            raise MCPConnectionError("MCP tool invocation failed") from None

    async def aclose(self) -> None:
        await self._stack.aclose()

    async def __aenter__(self) -> "MCPClientSession":
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        await self.aclose()
