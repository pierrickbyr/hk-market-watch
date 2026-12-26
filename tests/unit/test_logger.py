"""Unit tests for structured logging."""

import json
import logging
import sys

import pytest

from hkmw.common.logger import JsonFormatter, configure_logging, set_request_id


@pytest.fixture
def hkmw_logger():
    """Give the hkmw logger to a test, then restore its original state.

    getLogger("hkmw") returns the same object in the whole program, so without
    this a change made by one test would still be there in the next ones.
    """
    logger = logging.getLogger("hkmw")
    # list() makes a copy: the original list can change during the test.
    saved_handlers = list(logger.handlers)
    saved_level = logger.level
    saved_propagate = logger.propagate

    # The test runs here. The lines below run after it, even if it fails.
    yield logger

    logger.handlers = saved_handlers
    # setLevel, not an assignment: it also clears the levels cached by logging.
    logger.setLevel(saved_level)
    logger.propagate = saved_propagate


@pytest.fixture
def clean_request_id():
    """Remove the request id after a test, so that it cannot leak into the next one."""
    yield
    set_request_id(None)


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


def test_configure_logging_twice_keeps_one_handler(hkmw_logger):
    """Configuring twice keeps a single handler, so no line is printed twice."""
    configure_logging(logging.INFO)
    configure_logging(logging.INFO)

    assert len(hkmw_logger.handlers) == 1


def test_configure_logging_applies_last_level(hkmw_logger):
    """The last level wins, for the hkmw logger and for the loggers of its modules."""
    # Named like a module of the package: it has no level of its own and uses hkmw's.
    child = logging.getLogger("hkmw.test")

    configure_logging(logging.INFO)
    # This call also makes the child remember the answer, which setLevel must clear.
    assert not child.isEnabledFor(logging.DEBUG)

    configure_logging(logging.DEBUG)
    assert hkmw_logger.level == logging.DEBUG
    assert child.isEnabledFor(logging.DEBUG)


def test_configure_logging_does_not_propagate_to_root(hkmw_logger):
    """Messages stop at the hkmw logger, so the root handler cannot print them again."""
    configure_logging(logging.INFO)

    assert hkmw_logger.propagate is False


def test_json_formatter_includes_request_id(clean_request_id):
    """Once the request id is set, it is in the output without being passed to the logger."""
    set_request_id("abc-123")
    # The record knows nothing about the id: the formatter must add it by itself.
    record = logging.makeLogRecord({"msg": "hello", "levelname": "INFO"})

    result = json.loads(JsonFormatter().format(record=record))

    assert result["requestId"] == "abc-123"


def test_json_formatter_omits_request_id_when_not_set(clean_request_id):
    """Without a request id, such as on a local machine, the field is left out."""
    record = logging.makeLogRecord({"msg": "hello", "levelname": "INFO"})

    result = json.loads(JsonFormatter().format(record=record))

    # Fails if the formatter writes "requestId": null instead of no field at all.
    assert "requestId" not in result


def test_json_formatter_extra_cannot_overwrite_request_id(clean_request_id):
    """An extra field named requestId does not replace the real id of the request."""
    set_request_id("abc-123")
    record = logging.makeLogRecord({"msg": "hello", "levelname": "INFO", "requestId": "oops"})

    result = json.loads(JsonFormatter().format(record=record))

    assert result["requestId"] == "abc-123"
