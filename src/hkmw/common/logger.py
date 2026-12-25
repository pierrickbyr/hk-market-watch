"""Structured logging: one JSON object per line, for CloudWatch Logs."""

import json
import logging
import sys
from datetime import UTC, datetime

# Attributes that Python sets on every log record, such as lineno and pathname.
# Read from an empty record, so the list always matches the Python version in use.
# Any other attribute of a record was passed by the caller with extra=.
STANDARD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({})))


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
