"""Safe, user-scoped execution history serialization and keyset cursors."""

import base64
import hashlib
import hmac
import json
import re
from datetime import datetime, timezone

from backend.app.config import settings
from backend.app.services.automation_actions import AutomationActionError, validate_action_snapshot
from backend.app.services.automation_execution import safe_error_payload

EXECUTION_STATUSES = frozenset({"queued", "running", "retrying", "succeeded", "failed", "cancelled"})
CURSOR_MAX_LENGTH = 1024
_DECIMAL_ID = re.compile(r"^[1-9][0-9]{0,18}$")
MAX_BIGINT_ID = 9_223_372_036_854_775_807


class InvalidExecutionHistoryQuery(ValueError):
    """Invalid filter or cursor input; carries no request values in its message."""


def _valid_bigint_id(value: object) -> bool:
    return isinstance(value, str) and bool(_DECIMAL_ID.fullmatch(value)) and int(value) <= MAX_BIGINT_ID


def normalize_history_filters(
    *, automation_id: int | None, statuses: list[str] | None,
    created_from: datetime | None, created_before: datetime | None,
) -> tuple[tuple[str, ...], datetime | None, datetime | None]:
    normalized_statuses = tuple(sorted(set(statuses or ())))
    if any(item not in EXECUTION_STATUSES for item in normalized_statuses):
        raise InvalidExecutionHistoryQuery("Invalid execution history query")
    for value in (created_from, created_before):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise InvalidExecutionHistoryQuery("Invalid execution history query")
    start = created_from.astimezone(timezone.utc) if created_from else None
    before = created_before.astimezone(timezone.utc) if created_before else None
    if start is not None and before is not None and start >= before:
        raise InvalidExecutionHistoryQuery("Invalid execution history query")
    if automation_id is not None and automation_id < 1:
        raise InvalidExecutionHistoryQuery("Invalid execution history query")
    return normalized_statuses, start, before


def _filter_digest(
    automation_id: int | None, statuses: tuple[str, ...], start: datetime | None,
    before: datetime | None,
) -> str:
    payload = {
        "automation_id": automation_id,
        "statuses": statuses,
        "created_from": start.isoformat() if start else None,
        "created_before": before.isoformat() if before else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def encode_history_cursor(
    created_at: datetime, execution_id: int, *, automation_id: int | None,
    statuses: tuple[str, ...], start: datetime | None, before: datetime | None,
) -> str:
    payload = {
        "created_at": _utc(created_at).isoformat(),
        "id": str(execution_id),
        "filters": _filter_digest(automation_id, statuses, start, before),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    signature = hmac.new(settings.jwt_secret_key.encode(), raw, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(raw + signature).decode().rstrip("=")


def decode_history_cursor(
    cursor: str, *, automation_id: int | None, statuses: tuple[str, ...],
    start: datetime | None, before: datetime | None,
) -> tuple[datetime, int]:
    try:
        if not cursor or len(cursor) > CURSOR_MAX_LENGTH:
            raise ValueError
        encoded = cursor.encode("ascii")
        raw_signed = base64.urlsafe_b64decode(encoded + b"=" * (-len(encoded) % 4))
        if len(raw_signed) <= hashlib.sha256().digest_size:
            raise ValueError
        raw, supplied_signature = raw_signed[:-32], raw_signed[-32:]
        expected_signature = hmac.new(settings.jwt_secret_key.encode(), raw, hashlib.sha256).digest()
        if not hmac.compare_digest(supplied_signature, expected_signature):
            raise ValueError
        payload = json.loads(raw)
        if payload.get("filters") != _filter_digest(automation_id, statuses, start, before):
            raise ValueError
        execution_id = payload.get("id")
        if not _valid_bigint_id(execution_id):
            raise ValueError
        created_at = datetime.fromisoformat(payload["created_at"])
        if created_at.tzinfo is None or created_at.utcoffset() is None:
            raise ValueError
        return created_at.astimezone(timezone.utc), int(execution_id)
    except (ValueError, TypeError, KeyError, UnicodeError, json.JSONDecodeError):
        raise InvalidExecutionHistoryQuery("Invalid execution history query") from None


def safe_action_snapshot(snapshot: object) -> dict[str, str] | None:
    try:
        _definition, config = validate_action_snapshot(snapshot)  # type: ignore[arg-type]
    except (AutomationActionError, TypeError, ValueError):
        return None
    # The registry model is the allowlist. Never pass arbitrary stored JSON through.
    return {key: value for key, value in config.model_dump(mode="json").items() if isinstance(value, str)}


def safe_result_summary(snapshot: object, result: object) -> dict[str, str] | None:
    action = safe_action_snapshot(snapshot)
    if action is None or not isinstance(result, dict):
        return None
    action_type = action.get("action_type")
    expected_keys = {
        "create_task": {"action_type", "outcome", "task_id"},
        "record_activity": {"action_type", "outcome", "activity_id"},
    }.get(action_type)
    if expected_keys is None or set(result) != expected_keys:
        return None
    id_key = "task_id" if action_type == "create_task" else "activity_id"
    identifier = result.get(id_key)
    expected_outcome = "created" if action_type == "create_task" else "recorded"
    if (
        result.get("action_type") != action_type
        or result.get("outcome") != expected_outcome
        or not isinstance(identifier, str)
        or not _valid_bigint_id(identifier)
    ):
        return None
    return {"action_type": action_type, "outcome": expected_outcome, id_key: identifier}


def safe_error_fields(category: str | None) -> tuple[str | None, str | None]:
    if category is None:
        return None, None
    payload = safe_error_payload(category)
    return payload["error_category"], payload["error_summary"]
