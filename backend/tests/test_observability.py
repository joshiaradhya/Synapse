import json
import logging
import asyncio

from backend.app.observability import (
    ContextFilter,
    JsonFormatter,
    configure_logging,
    normalize_request_id,
    request_id_var,
)


def test_request_id_validation():
    assert normalize_request_id("trace-abc_42") == "trace-abc_42"
    assert normalize_request_id("x" * 65) is None
    assert normalize_request_id("bad id") is None
    assert normalize_request_id(None) is None


def test_json_formatter_contains_safe_structured_fields_and_not_message_details():
    token = request_id_var.set("trace-safe")
    try:
        record = logging.LogRecord("test", logging.ERROR, "", 1, "database_error", (), None)
        record.event = "database_error"
        record.method = "GET"
        record.route = "/health/ready"
        record.status_code = 503
        record.error_category = "OperationalError"
        ContextFilter().filter(record)
        output = JsonFormatter().format(record)
    finally:
        request_id_var.reset(token)
    data = json.loads(output)
    assert data["event"] == "database_error"
    assert data["request_id"] == "trace-safe"
    assert "password" not in output and "postgresql://" not in output
    assert data["status_code"] == 503


def test_json_formatter_includes_execution_lifecycle_ids_and_bounded_timing_fields():
    record = logging.LogRecord("test", logging.INFO, "", 1, "execution_succeeded", (), None)
    record.event = "execution_succeeded"
    record.execution_id = "922337"
    record.automation_id = "42"
    record.attempt_number = 2
    record.queue_wait_ms = 150
    record.duration_ms = 29
    ContextFilter().filter(record)
    data = json.loads(JsonFormatter().format(record))
    assert data["execution_id"] == "922337"
    assert data["automation_id"] == "42"
    assert data["attempt_number"] == 2
    assert data["queue_wait_ms"] == 150
    assert data["duration_ms"] == 29


def test_logging_initialization_does_not_duplicate_handler():
    root = logging.getLogger()
    before = sum(bool(getattr(h, "_synapse_handler", False)) for h in root.handlers)
    configure_logging()
    configure_logging()
    after = sum(bool(getattr(h, "_synapse_handler", False)) for h in root.handlers)
    assert after == max(before, 1)


def test_context_ids_are_isolated_between_concurrent_tasks():
    async def capture(value):
        token = request_id_var.set(value)
        await asyncio.sleep(0)
        current = request_id_var.get()
        request_id_var.reset(token)
        return current

    async def run():
        return await asyncio.gather(capture("request-a"), capture("request-b"))

    assert asyncio.run(run()) == ["request-a", "request-b"]
