"""Unit tests for structured logging."""

import json
import logging
import sys

from hkmw.common.logger import JsonFormatter


def test_json_formatter_outputs_message_and_level():
    """A record becomes a JSON object that holds its message and level."""
    # A record built by hand: no logger or handler is needed to test the format.
    record = logging.makeLogRecord({"msg": "hello", "levelname": "INFO"})

    # json.loads also proves that the output is valid JSON.
    result = json.loads(JsonFormatter().format(record=record))

    assert result["message"] == "hello"
    assert result["level"] == "INFO"


def test_json_formatter_merges_args_into_message():
    """Values passed to the logger are merged into the message."""
    # Same record as logger.info("saved %s KB", 12): the logger stores args as a tuple.
    record = logging.makeLogRecord({"msg": "saved %s KB", "args": (12,), "levelname": "INFO"})

    result = json.loads(JsonFormatter().format(record=record))

    assert result["message"] == "saved 12 KB"


def test_json_formatter_outputs_logger_name():
    """The logger name is in the output, so a line can be traced to its module."""
    # The name a module gets from logging.getLogger(__name__).
    record = logging.makeLogRecord(
        {"name": "hkmw.common.http_client", "msg": "hello", "levelname": "INFO"}
    )

    result = json.loads(JsonFormatter().format(record=record))

    assert result["logger"] == "hkmw.common.http_client"


def test_json_formatter_outputs_utc_timestamp():
    """The timestamp is the time of the record, in UTC and ISO 8601 format."""
    # created is in seconds since 1970-01-01 UTC. Setting it makes the result predictable.
    record = logging.makeLogRecord({"created": 0, "msg": "hello", "levelname": "INFO"})

    result = json.loads(JsonFormatter().format(record=record))

    # +00:00 marks UTC, so the test also fails if the local time zone is used.
    assert result["timestamp"] == "1970-01-01T00:00:00+00:00"


def test_json_formatter_includes_extra_fields():
    """Fields passed with extra= are in the output, without Python's standard attributes."""
    # Same record as logger.info("hello", extra={"source": "hkma"}): the logger sets
    # each extra field as an attribute of the record.
    record = logging.makeLogRecord({"source": "hkma", "msg": "hello", "levelname": "INFO"})

    result = json.loads(JsonFormatter().format(record=record))

    assert result["source"] == "hkma"
    # Fails if the formatter copies every attribute instead of only the extra ones.
    assert "lineno" not in result


def test_json_formatter_extra_cannot_overwrite_level():
    """An extra field named level does not replace the real level of the record."""
    # Otherwise an error could disappear from a CloudWatch filter on level = "ERROR".
    record = logging.makeLogRecord({"levelname": "ERROR", "level": "oops"})

    result = json.loads(JsonFormatter().format(record=record))

    assert result["level"] == "ERROR"


def test_json_formatter_includes_traceback():
    """An exception is logged with its traceback, still on a single line."""
    # A real error, raised and caught, so that Python builds a real traceback.
    # sys.exc_info() is what logger.exception() stores, and only works in the except.
    try:
        raise ValueError("bad data")
    except ValueError:
        record = logging.makeLogRecord(
            {"msg": "failed", "levelname": "ERROR", "exc_info": sys.exc_info()}
        )

    output = JsonFormatter().format(record=record)
    result = json.loads(output)

    # "in", not "==": a traceback also holds file paths and line numbers that change.
    assert "ValueError: bad data" in result["exception"]
    # One JSON object per line: json.dumps escapes the line breaks of the traceback.
    assert "\n" not in output
