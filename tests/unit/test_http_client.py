"""Unit tests for HttpClient."""

import pytest
import requests

from hkmw.common.errors import (
    NetworkError,
    PermanentHttpError,
    RateLimitedError,
    TransientHttpError,
)
from hkmw.common.http_client import DEFAULT_TIMEOUT, HttpClient
from tests.unit.fakes import FakeSession, fake_response


def test_get_returns_raw_body_on_200():
    """A 200 response returns its raw body after one call, with the URL and default timeout."""
    fake_session = FakeSession([fake_response(body=b"hello")])

    client = HttpClient(session=fake_session, sleep=None)
    result = client.get(url="https://example.com")

    # The body comes back as raw bytes, untouched by the client.
    assert result == b"hello"

    # Exactly one call, with the URL and the client's default timeout: no retry on success.
    assert fake_session.calls == [{"url": "https://example.com", "timeout": DEFAULT_TIMEOUT}]


def test_get_uses_timeout_given_to_constructor():
    """A timeout passed to the constructor is sent on every call instead of the default."""
    fake_session = FakeSession([fake_response(body=b"hello")])
    client = HttpClient(session=fake_session, sleep=None, timeout=(1, 2))

    client.get(url="https://example.com")

    # The (connect, read) tuple reaches the session unchanged.
    assert fake_session.calls == [{"url": "https://example.com", "timeout": (1, 2)}]


def test_get_raises_permanent_error_on_404():
    """A 404 raises PermanentHttpError after a single call, with no retry."""
    fake_session = FakeSession([fake_response(status_code=404)])
    client = HttpClient(session=fake_session, sleep=None)

    with pytest.raises(PermanentHttpError) as exc_info:
        client.get(url="https://example.com")

    # The exception carries what a caller needs to log or report the failure.
    assert exc_info.value.status_code == 404
    assert exc_info.value.url == "https://example.com"

    # Exactly one call: a permanent error must not be retried.
    assert fake_session.calls == [{"url": "https://example.com", "timeout": DEFAULT_TIMEOUT}]


@pytest.mark.parametrize("error_code", [400, 401, 403, 404, 408])
def test_get_raise_permanent_error_on_specific_400(error_code):
    """Each permanent client error raises PermanentHttpError after a single call, with no retry."""
    fake_session = FakeSession([fake_response(status_code=error_code)])
    client = HttpClient(session=fake_session, sleep=None)

    with pytest.raises(PermanentHttpError) as exc_info:
        client.get(url="https://example.com")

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

    result = client.get(url="https://example.com")

    # The body of the successful attempt comes back untouched.
    assert result == b"ok"

    # Two calls: the failed attempt and one retry, same URL and timeout.
    assert fake_session.calls == [
        {"url": "https://example.com", "timeout": DEFAULT_TIMEOUT},
        {"url": "https://example.com", "timeout": DEFAULT_TIMEOUT},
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
        client.get(url="https://example.com")

    # The exception says what failed and how hard the client tried.
    assert exc_info.value.status_code == 503
    assert exc_info.value.url == "https://example.com"
    assert exc_info.value.attempts == 4

    # One attempt plus three retries, then the client gives up.
    assert len(fake_session.calls) == 4

    # Growing pauses between attempts, and none after the last one.
    assert sleeps == [1, 2, 4]


def test_get_retries_once_on_timeout_then_returns_body():
    """A timeout is retried after a 1 s pause, and the next 200 returns its body."""
    fake_session = FakeSession(
        [
            # The exception itself, not a response: FakeSession raises it,
            # the way a real session raises when the server does not answer.
            requests.Timeout(),
            fake_response(body=b"ok"),
        ]
    )
    # A list's append method works as a fake sleep: it records each delay
    # instead of waiting, so the test runs instantly.
    sleeps = []
    client = HttpClient(session=fake_session, sleep=sleeps.append)

    result = client.get(url="https://example.com")

    # The body of the successful retry comes back untouched.
    assert result == b"ok"

    # Two calls: the attempt that timed out still counts, then one retry.
    assert fake_session.calls == [
        {"url": "https://example.com", "timeout": DEFAULT_TIMEOUT},
        {"url": "https://example.com", "timeout": DEFAULT_TIMEOUT},
    ]

    # No response means no Retry-After, so the pause is the first backoff delay.
    assert sleeps == [1]


def test_get_raises_network_error_when_connection_keeps_failing():
    """A connection error on every attempt raises NetworkError after 4 calls and 3 pauses."""
    # Exactly four exception items, one per attempt: a fifth call would exhaust
    # the scenario and fail the test. A list comprehension builds four distinct
    # instances, one per attempt, like four separate failures on the network.
    fake_session = FakeSession([requests.ConnectionError() for _ in range(4)])
    # A list's append method works as a fake sleep: it records each delay instead of waiting.
    sleeps = []
    client = HttpClient(session=fake_session, sleep=sleeps.append)

    with pytest.raises(NetworkError) as exc_info:
        client.get(url="https://example.com")

    # No status code here: the server never answered. The error says which URL
    # failed and how hard the client tried.
    assert exc_info.value.url == "https://example.com"
    assert exc_info.value.attempts == 4

    # The original requests exception is kept as the cause (raise ... from exc),
    # so the logs show the real network failure under the NetworkError.
    assert isinstance(exc_info.value.__cause__, requests.ConnectionError)

    # Same retry policy as for a 503: one attempt plus three retries.
    assert len(fake_session.calls) == 4

    # No response means no Retry-After: plain backoff, and no pause after the last attempt.
    assert sleeps == [1, 2, 4]


def test_get_lets_missing_schema_escape_without_retry():
    """A malformed URL raises MissingSchema unchanged, after one call, with no retry."""
    fake_session = FakeSession(
        [
            # What requests raises for a URL without http:// or https://: a bug
            # in our code, not a network failure.
            requests.exceptions.MissingSchema(),
        ]
    )
    # A list's append method works as a fake sleep: it records each delay instead of waiting.
    sleeps = []
    client = HttpClient(session=fake_session, sleep=sleeps.append)

    # The original exception escapes as itself, not wrapped in NetworkError:
    # MissingSchema is not a Timeout or a ConnectionError, so the client's
    # except clause does not match it.
    with pytest.raises(requests.exceptions.MissingSchema):
        client.get(url="example.com")

    # Exactly one call: retrying a typo would never succeed.
    assert len(fake_session.calls) == 1

    # No pause: the client gave up at once instead of waiting for nothing.
    assert sleeps == []


def test_get_waits_retry_after_on_429_then_returns_body():
    """A 429 is retried after the delay the server asks for in Retry-After."""
    fake_session = FakeSession(
        [
            # Header values are always strings, exactly as they come over the wire.
            fake_response(status_code=429, headers={"Retry-After": "3"}),
            fake_response(body=b"ok"),
        ]
    )
    # A list's append method works as a fake sleep: it records each delay instead of waiting.
    sleeps = []
    client = HttpClient(session=fake_session, sleep=sleeps.append)

    result = client.get(url="https://example.com")

    # The body of the successful retry comes back untouched.
    assert result == b"ok"

    # Two calls: the rate-limited attempt and one retry.
    assert len(fake_session.calls) == 2

    # The pause comes from the server's header (3), not from BACKOFF_DELAYS (1).
    assert sleeps == [3]


def test_get_falls_back_to_backoff_on_429_without_retry_after():
    """A 429 without Retry-After is retried after the normal backoff delay."""
    fake_session = FakeSession(
        [
            # No headers at all: the server gave no hint on how long to wait.
            fake_response(status_code=429),
            fake_response(body=b"ok"),
        ]
    )
    # A list's append method works as a fake sleep: it records each delay instead of waiting.
    sleeps = []
    client = HttpClient(session=fake_session, sleep=sleeps.append)

    result = client.get(url="https://example.com")

    # A missing header must not crash the client: the retry still returns the body.
    assert result == b"ok"

    # Two calls: the rate-limited attempt and one retry.
    assert len(fake_session.calls) == 2

    # No header, so the client uses the first value of BACKOFF_DELAYS.
    assert sleeps == [1]


def test_get_raises_rate_limited_error_when_retry_after_exceeds_cap():
    """A Retry-After above the cap raises RateLimitedError at once, with no sleep and no retry."""
    # Only one response: if the client retried, the scenario would be exhausted
    # and the test would fail.
    fake_session = FakeSession(
        [
            # 120 s is above MAX_RETRY_AFTER: the client must give up instead of waiting.
            fake_response(status_code=429, headers={"Retry-After": "120"}),
        ]
    )
    # A list's append method works as a fake sleep: it records each delay instead of waiting.
    sleeps = []
    client = HttpClient(session=fake_session, sleep=sleeps.append)

    with pytest.raises(RateLimitedError) as exc_info:
        client.get(url="https://example.com")

    # The exception carries the code the server sent and the URL, for the logs.
    assert exc_info.value.status_code == 429
    assert exc_info.value.url == "https://example.com"

    # It also carries the wait the server asked for, converted from string to int,
    # so the caller knows when it is worth trying again.
    assert exc_info.value.retry_after == 120

    # Exactly one call: the client gave up instead of retrying.
    assert fake_session.calls == [{"url": "https://example.com", "timeout": DEFAULT_TIMEOUT}]

    # sleep was never called: waiting 120 s would blow the Lambda time budget.
    assert sleeps == []
