"""Application settings read from environment variables."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from hkmw.common.errors import ConfigError

# Level names accepted in LOG_LEVEL. logging.getLevelNamesMapping() also holds
# NOTSET, which on a named logger means "use the parent's level" rather than
# "log everything", and the aliases WARN and FATAL. They are left out so that
# each level has one spelling and a typo fails loudly at startup.
ALLOWED_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


@dataclass(frozen=True)
class Settings:
    """Settings the application needs, loaded once at startup.

    Frozen so that no code can change a setting after it was loaded.

    Attributes:
        log_level: Logging level as an int, such as ``logging.INFO`` (20).
    """

    log_level: int

    @classmethod
    def load_settings(cls, env: Mapping[str, str]) -> "Settings":
        """Build a Settings from environment variables.

        A classmethod, because it creates the Settings: no instance exists yet.
        The variables are passed in instead of read from ``os.environ``, so
        tests can give a plain dict.

        Args:
            env: Environment variables, such as ``os.environ``.

        Returns:
            A new Settings. A missing ``LOG_LEVEL`` gives INFO.

        Raises:
            ConfigError: If ``LOG_LEVEL`` is not one of ``ALLOWED_LOG_LEVELS``.
        """
        # The default is a name, so it goes through the same check as the input.
        raw = env.get("LOG_LEVEL", "INFO")
        # Strip and uppercase, so " warning " from a .env file is still accepted.
        name = raw.strip().upper()
        if name not in ALLOWED_LOG_LEVELS:
            # The raw value, quoted, so a blank or a typo is visible in the log.
            # Sorted, because a frozenset prints in no fixed order.
            allowed = ", ".join(sorted(ALLOWED_LOG_LEVELS))
            raise ConfigError(f"Invalid LOG_LEVEL {raw!r}: expected one of {allowed}")

        # Turn the name into its int, such as "DEBUG" into 10. Indexing, not
        # .get(): the check above guarantees the key, so a miss would be a bug.
        level = logging.getLevelNamesMapping()[name]
        return cls(log_level=level)
