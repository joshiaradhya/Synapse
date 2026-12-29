from __future__ import annotations

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from backend.app.config import settings


def _fernet() -> Fernet:
    key = settings.mcp_credential_encryption_key
    if not key:
        raise RuntimeError("MCP credential protection is not configured")
    return Fernet(key.encode("ascii"))


def _encrypt_payload(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 64_000:
        raise ValueError("Tool arguments exceed the supported size")
    return _fernet().encrypt(encoded.encode("utf-8")).decode("ascii")


def encrypt_arguments(arguments: dict) -> str:
    """Encrypt an argument object (kept for older stored approvals/tests)."""
    return _encrypt_payload(arguments)


def erased_approval_payload() -> str:
    """Keep the non-null DB invariant with a non-sensitive terminal marker."""
    return "ERASED"


def encrypt_approval_context(
    arguments: dict, *, messages: list[dict], model_tool_name: str, conversation_id: str | None = None,
) -> str:
    """Store bounded continuation context alongside the exact approved arguments.

    This uses the existing encrypted approval column, so it needs no schema
    change. Context is encrypted and expires with the approval. A versioned
    envelope preserves compatibility with argument-only approvals.
    """
    if not isinstance(model_tool_name, str) or len(model_tool_name) > 256:
        raise ValueError("Tool continuation context is invalid")
    if conversation_id is not None and (not isinstance(conversation_id, str) or len(conversation_id) > 80):
        raise ValueError("Tool continuation context is invalid")
    if not isinstance(messages, list):
        raise ValueError("Tool continuation context is too large")
    if len(messages) > 25:
        # Keep the system policy and the most recent conversation turns,
        # including the latest tool call/result pair, within the storage cap.
        messages = [messages[0], *messages[-24:]] if messages[0].get("role") == "system" else messages[-25:]
    bounded_messages: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict) or message.get("role") not in {"system", "user", "assistant", "tool"}:
            raise ValueError("Tool continuation context is invalid")
        content = message.get("content", "")
        if not isinstance(content, str):
            raise ValueError("Tool continuation context is invalid")
        bounded_message: dict[str, Any] = {"role": message["role"], "content": content[:8000]}
        if message["role"] == "assistant" and "tool_calls" in message:
            tool_calls = message["tool_calls"]
            if not isinstance(tool_calls, list) or len(tool_calls) > 1:
                raise ValueError("Tool continuation context is invalid")
            try:
                calls_size = len(json.dumps(tool_calls, ensure_ascii=True, allow_nan=False).encode("utf-8"))
            except (TypeError, ValueError):
                raise ValueError("Tool continuation context is invalid") from None
            if calls_size > 16_000:
                raise ValueError("Tool continuation context is too large")
            bounded_message["tool_calls"] = tool_calls
        bounded_messages.append(bounded_message)
    return _encrypt_payload({
        "_synapse_approval_version": 1,
        "arguments": arguments,
        "messages": bounded_messages,
        "model_tool_name": model_tool_name,
        "conversation_id": conversation_id,
    })


def decrypt_approval_payload(ciphertext: str) -> dict[str, Any]:
    try:
        payload = json.loads(_fernet().decrypt(ciphertext.encode("ascii")))
    except (InvalidToken, UnicodeDecodeError, ValueError, TypeError):
        raise RuntimeError("Stored tool approval is unavailable") from None
    if not isinstance(payload, dict):
        raise RuntimeError("Stored tool approval is unavailable")
    return payload


def extract_approval_arguments(payload: dict[str, Any]) -> dict:
    if payload.get("_synapse_approval_version") == 1:
        arguments = payload.get("arguments")
        if not isinstance(arguments, dict):
            raise RuntimeError("Stored tool approval is unavailable")
        return arguments
    return payload


def decrypt_arguments(ciphertext: str) -> dict:
    return extract_approval_arguments(decrypt_approval_payload(ciphertext))
