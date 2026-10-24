import json
import logging

from src.backend.logging_config import JSONFormatter


def _make_record(
    msg: str = "test message",
    level: int = logging.INFO,
    exc_info: tuple | None = None,
    **extra: object,
) -> logging.LogRecord:
    record = logging.LogRecord("test_logger", level, "test.py", 42, msg, (), exc_info)
    for k, v in extra.items():
        setattr(record, k, v)
    return record


def test_json_formatter_outputs_valid_json():
    entry = json.loads(JSONFormatter().format(_make_record()))
    assert entry["severity"] == "INFO"
    assert entry["message"] == "test message"
    assert "timestamp" in entry
    assert entry["logger"] == "test_logger"
    assert entry["lineno"] == 42


def test_severity_mapping():
    fmt = JSONFormatter()
    for level, name in [(logging.WARNING, "WARNING"), (logging.ERROR, "ERROR")]:
        entry = json.loads(fmt.format(_make_record(level=level)))
        assert entry["severity"] == name


def test_extra_fields_included():
    entry = json.loads(JSONFormatter().format(_make_record(request_id="abc123")))
    assert entry["request_id"] == "abc123"


def test_exception_included():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        exc_info = sys.exc_info()

    entry = json.loads(JSONFormatter().format(_make_record(exc_info=exc_info)))
    assert "ValueError: boom" in entry["exception"]
