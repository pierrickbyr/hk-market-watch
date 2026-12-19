"""Unit tests for HttpClient."""

import pytest

from hkmw.common.errors import PermanentHttpError, TransientHttpError
from hkmw.common.http_client import HttpClient
from tests.unit.fakes import FakeSession, fake_response


def test_get_returns_raw_body_on_200():
    """A 200 response returns its raw body after exactly one call with the given URL and timeout."""
    fake_session = FakeSession([fake_response(body=b"hello")])

    client = HttpClient(session=fake_session, sleep=None)
    result = client.get(url="https://example.com", timeout=5)

    # The body comes back as raw bytes, untouched by the client.
    assert result == b"hello"

    # Exactly one call, with the URL and timeout the caller gave: no retry on success.
    assert fake_session.calls == [{"url": "https://example.com", "timeout": 5}]


def test_get_raises_permanent_error_on_404():
    """A 404 raises PermanentHttpError after a single call, with no retry."""
    fake_session = FakeSession([fake_response(status_code=404)])
    client = HttpClient(session=fake_session, sleep=None)

    with pytest.raises(PermanentHttpError) as exc_info:
        client.get(url="https://example.com", timeout=5)

    # The exception carries what a caller needs to log or report the failure.
    assert exc_info.value.status_code == 404
    assert exc_info.value.url == "https://example.com"

    # Exactly one call: a permanent error must not be retried.
    assert fake_session.calls == [{"url": "https://example.com", "timeout": 5}]


@pytest.mark.parametrize("error_code", [400, 401, 403, 404, 408])
def test_get_raise_permanent_error_on_specific_400(error_code):
    """Each permanent client error raises PermanentHttpError after a single call, with no retry."""
    fake_session = FakeSession([fake_response(status_code=error_code)])
    client = HttpClient(session=fake_session, sleep=None)

    with pytest.raises(PermanentHttpError) as exc_info:
        client.get(url="https://example.com", timeout=5)

    # The exception carries the exact code, so the logs say which error it was.
    assert exc_info.value.status_code == error_code
    assert exc_info.value.url == "https://example.com"

    # Exactly one call: a permanent error must not be retried.
    assert len(fake_session.calls) == 1


def test_get_retries_once_on_503_then_returns_body():
    """A 503 is retried after a 1 s pause, and the next 200 returns its body."""
    fake_session = FakeSession(
        [
            fake_response(status_code=503),
            fake_response(body=b"ok"),
        ]
    )
    # A list's append method works as a fake sleep: it records each delay
    # instead of waiting, so the test runs instantly.
    sleeps = []
    client = HttpClient(session=fake_session, sleep=sleeps.append)

    result = client.get(url="https://example.com", timeout=5)

    # The body of the successful attempt comes back untouched.
    assert result == b"ok"

    # Two calls: the failed attempt and one retry, same URL and timeout.
    assert fake_session.calls == [
        {"url": "https://example.com", "timeout": 5},
        {"url": "https://example.com", "timeout": 5},
    ]

    # One pause, before the retry, using the first backoff delay.
    assert sleeps == [1]


def test_get_raises_transient_error_when_503_persists():
    """A 503 on every attempt raises TransientHttpError after 4 calls and 3 pauses."""
    # Exactly four responses: a fifth call would exhaust the scenario and fail the test.
    fake_session = FakeSession([fake_response(status_code=503)] * 4)
    # A list's append method works as a fake sleep: it records each delay instead of waiting.
    sleeps = []
    client = HttpClient(session=fake_session, sleep=sleeps.append)

    with pytest.raises(TransientHttpError) as exc_info:
        client.get(url="https://example.com", timeout=5)

    # The exception says what failed and how hard the client tried.
    assert exc_info.value.status_code == 503
    assert exc_info.value.url == "https://example.com"
    assert exc_info.value.attempts == 4

    # One attempt plus three retries, then the client gives up.
    assert len(fake_session.calls) == 4

    # Growing pauses between attempts, and none after the last one.
    assert sleeps == [1, 2, 4]
