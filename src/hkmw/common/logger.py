"""Structured logging: one JSON object per line, for CloudWatch Logs."""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

# Attributes that Python sets on every log record, such as lineno and pathname.
# Read from an empty record, so the list always matches the Python version in use.
# Any other attribute of a record was passed by the caller with extra=.
STANDARD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({})))

# Id of the current Lambda invocation, or None outside Lambda. It is kept here, not
# passed with extra=, so that every line has it, whichever module writes the line.
_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


class JsonFormatter(logging.Formatter):
    """Formatter that turns a log record into a JSON string.

    JSON lets CloudWatch Logs Insights filter on a field, such as the level,
    instead of searching in plain text.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Return the record as a JSON string.

        Args:
            record: Log record created by a logger.

        Returns:
            A JSON object with the keys ``logger``, ``timestamp``, ``message``
            and ``level``, plus one key for each field passed with ``extra=``.
            Also ``requestId`` if it was set, and ``exception`` if there is one.
        """
        # The time of the event, not of the formatting. Without tz, the result would
        # be in the local time of the machine and have no offset.
        dt_utc = datetime.fromtimestamp(record.created, tz=UTC)

        # Extra fields go in first: our own fields are written after them, so an
        # extra with the same name, such as level, cannot replace the real value.
        fields = {}
        for name, value in vars(record).items():
            if name not in STANDARD_ATTRIBUTES:
                fields[name] = value

        # The keys are our own names, not Python's internal name, msg and levelname.
        # getMessage() merges the args into the text; record.msg is only the template.
        fields.update(
            {
                "logger": record.name,
                "timestamp": dt_utc.isoformat(),
                "message": record.getMessage(),
                "level": record.levelname,
            }
        )

        # Read for every line, because the id changes at each invocation. Same key as
        # in Lambda's own JSON logs, so one query finds both.
        request_id = _request_id.get()
        if request_id is not None:
            fields["requestId"] = request_id

        if record.exc_info:
            fields["exception"] = self.formatException(record.exc_info)

        return json.dumps(fields)


def configure_logging(level: int) -> None:
    """Send the logs of the application to stdout, as JSON.

    Called once at startup. Calling it again is safe: it replaces the handler
    instead of adding a second one, which would print every line twice.

    Args:
        level: Logging level as an int, such as ``Settings.log_level``.
    """
    # Parent of every logger named after a module of the package, such as
    # hkmw.common.http_client: their messages travel up to this handler.
    logger = logging.getLogger("hkmw")

    # On Lambda, stdout goes to CloudWatch Logs.
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    # An assignment, not addHandler: the new list replaces any previous handler.
    logger.handlers = [handler]

    # setLevel, not an assignment: loggers remember which levels are enabled, and
    # only setLevel clears that memory when the level changes.
    logger.setLevel(level)

    # Messages stop here. Lambda puts its own handler on the root logger, which
    # would otherwise print every line a second time.
    logger.propagate = False


def set_request_id(request_id: str | None) -> None:
    """Set the request id that is added to every log line.

    Called by the Lambda handlers at the start of each invocation, because Lambda
    reuses the same process: without it, the lines would keep the previous id.

    Args:
        request_id: Id of the invocation, such as ``context.aws_request_id``, or
            None to remove it.
    """
    _request_id.set(request_id)
