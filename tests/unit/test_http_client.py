"""Unit tests for HttpClient."""

import pytest

from hkmw.common.errors import PermanentHttpError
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
    
    fake_session = FakeSession([fake_response(status_code=error_code)])
    client = HttpClient(session=fake_session, sleep=None)

    with pytest.raises(PermanentHttpError) as exc_info:
        client.get(url="https://example.com", timeout=5)

    assert exc_info.value.status_code == error_code
    assert exc_info.value.url == "https://example.com"
