"""Unit tests for configuration loading."""

import logging
from dataclasses import FrozenInstanceError

import pytest

from hkmw.common.config import Settings
from hkmw.common.errors import ConfigError


def test_load_settings_defaults_to_info_when_log_level_missing():
    """A missing LOG_LEVEL gives INFO, the level used in production."""
    # Empty dict: the variable is missing, and the real shell cannot leak in.
    env = {}

    settings = Settings.load_settings(env=env)

    assert settings.log_level == logging.INFO


def test_load_settings_reads_log_level_from_env():
    """A valid LOG_LEVEL name is turned into its logging int."""
    # DEBUG differs from the default, so a loader that ignores env cannot pass.
    env = {"LOG_LEVEL": "DEBUG"}

    settings = Settings.load_settings(env=env)

    assert settings.log_level == logging.DEBUG


@pytest.mark.parametrize("value", ["LOUD", "NOTSET", "WARN", "20", ""])
def test_load_settings_rejects_invalid_log_level(value):
    """A LOG_LEVEL outside ALLOWED_LOG_LEVELS raises ConfigError instead of a silent default."""
    # A typo, an excluded name, a number and a blank value: all must fail at startup.
    env = {"LOG_LEVEL": value}

    with pytest.raises(ConfigError):
        Settings.load_settings(env=env)


def test_config_error_message_names_the_invalid_value():
    """The ConfigError message shows the bad value, so a typo can be fixed from the log alone."""
    env = {"LOG_LEVEL": "LOUD"}

    # match is a regex searched in str(exception).
    with pytest.raises(ConfigError, match="LOUD"):
        Settings.load_settings(env=env)


def test_load_settings_normalises_case_and_whitespace():
    """LOG_LEVEL is stripped and uppercased, so " warning " is read as WARNING."""
    # Stray spaces and lowercase are common when a value is typed in a .env file or a console.
    env = {"LOG_LEVEL": " warning "}

    settings = Settings.load_settings(env=env)

    assert settings.log_level == logging.WARNING


def test_settings_is_immutable():
    """A loaded Settings cannot be changed: assigning a field raises FrozenInstanceError."""
    settings = Settings.load_settings(env={})

    # Guards frozen=True: if someone removes it, this test fails.
    with pytest.raises(FrozenInstanceError):
        settings.log_level = logging.DEBUG
