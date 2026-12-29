import contextvars
import json
import logging
import re
import sys
from datetime import datetime, timezone

from backend.app.config import settings

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
SERVICE_NAME = "synapse-api"


def normalize_request_id(value: str | None) -> str | None:
    if value is None or len(value) > 64 or not REQUEST_ID_PATTERN.fullmatch(value):
        return None
    return value


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        if not getattr(record, "service", None):
            record.service = SERVICE_NAME
        record.environment = settings.environment
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "service": getattr(record, "service", SERVICE_NAME),
            "environment": getattr(record, "environment", settings.environment),
            "event": getattr(record, "event", record.getMessage()),
            "request_id": getattr(record, "request_id", request_id_var.get()),
        }
        for field in (
            "method", "route", "status_code", "duration_ms", "error_category",
            "worker_id", "execution_id", "attempt_number", "schema_revision",
            "registry_version", "supported_actions", "active_count", "execution_status",
            "automation_id", "definition_version", "trigger_type", "retry_of_execution_id",
            "queue_wait_ms", "retry_in_ms",
        ):
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


class DevelopmentFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        fields = [
            f"service={getattr(record, 'service', SERVICE_NAME)}",
            f"request_id={getattr(record, 'request_id', request_id_var.get())}",
        ]
        for field in (
            "method", "route", "status_code", "duration_ms", "error_category",
            "worker_id", "execution_id", "attempt_number",
            "automation_id", "definition_version", "trigger_type", "retry_of_execution_id",
            "queue_wait_ms", "retry_in_ms",
        ):
            value = getattr(record, field, None)
            if value is not None:
                fields.append(f"{field}={value}")
        return f"{record.levelname} {getattr(record, 'event', record.getMessage())} " + " ".join(fields)


def configure_logging() -> None:
    root = logging.getLogger()
    handler = next((h for h in root.handlers if getattr(h, "_synapse_handler", False)), None)
    if handler is None:
        handler = logging.StreamHandler(sys.stderr)
        handler._synapse_handler = True  # type: ignore[attr-defined]
        handler.addFilter(ContextFilter())
        root.addHandler(handler)
    handler.setFormatter(JsonFormatter() if settings.environment == "production" else DevelopmentFormatter())
    root.setLevel(logging.INFO)
    # MCP SDK/http transport INFO messages include protocol session identifiers
    # and upstream URLs. Synapse records only its own safe lifecycle events.
    logging.getLogger("mcp").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)


def log_event(logger: logging.Logger, level: int, event: str, **fields: object) -> None:
    logger.log(level, event, extra={"event": event, **fields})
