"""Unit tests for HttpClient."""

from hkmw.common.http_client import HttpClient
from tests.unit.fakes import FakeSession, fake_response


def test_http_client():
    """A 200 response returns its raw body after exactly one call with the given URL and timeout."""
    fake_session = FakeSession([fake_response(body=b"hello")])

    client = HttpClient(session=fake_session, sleep=None)
    result = client.get(url="https://example.com", timeout=5)

    assert result == b"hello"

    assert fake_session.calls == [{"url": "https://example.com", "timeout": 5}]
