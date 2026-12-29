"""Unit tests for the HKMA client."""

import pytest

from hkmw.common.errors import HkmaApiError, TooManyPagesError
from hkmw.common.http_client import HttpClient
from hkmw.ingestion.hkma.client import fetch_pages
from tests.unit.fakes import FakeSession, fake_response

# Bodies in the shape HKMA sends. datasize only counts the rows of its own page.
PAGE = (
    b'{"header": {"success": true, "err_code": "0000", "err_msg": "No error found"}, '
    b'"result": {"datasize": 1, "records": [{"end_of_date": "2026-12-24"}]}}'
)
TWO_ROWS_PAGE = (
    b'{"header": {"success": true, "err_code": "0000"}, "result": {"datasize": 2, '
    b'"records": [{"end_of_date": "2026-12-24"}, {"end_of_date": "2026-12-23"}]}}'
)

# What HKMA answers for an offset past the last row: a success, with no rows.
EMPTY_PAGE = (
    b'{"header": {"success": true, "err_code": "1001"}, "result": {"datasize": 0, "records": []}}'
)

# Made-up failure. The empty records matter: without the success check, this
# body would pass for the last page.
ERROR_PAGE = (
    b'{"header": {"success": false, "err_code": "9999", "err_msg": "System error"}, '
    b'"result": {"datasize": 0, "records": []}}'
)


def test_fetch_pages_returns_raw_page_and_stops_on_empty_page():
    """One page of data, then an empty page: only the first is returned, as raw bytes."""
    session = FakeSession([fake_response(body=PAGE), fake_response(body=EMPTY_PAGE)])
    client = HttpClient(session=session, sleep=None)

    pages = fetch_pages(client=client, url="https://example.com", pagesize=1000)

    # The raw bytes come back untouched, and the empty page is left out.
    assert pages == [PAGE]

    # Two calls: the empty page has to be requested to know it is the end.
    assert len(session.calls) == 2


def test_fetch_pages_moves_offset_by_rows_received():
    """The offset moves forward by the rows received, not by 1 or by pagesize."""
    session = FakeSession(
        [
            fake_response(body=TWO_ROWS_PAGE),
            fake_response(body=PAGE),
            fake_response(body=EMPTY_PAGE),
        ]
    )
    client = HttpClient(session=session, sleep=None)

    pages = fetch_pages(client=client, url="https://example.com", pagesize=2)

    assert pages == [TWO_ROWS_PAGE, PAGE]

    # 0, then 0 + 2 rows, then 2 + 1 row. pagesize never changes.
    assert [call["url"] for call in session.calls] == [
        "https://example.com?pagesize=2&offset=0",
        "https://example.com?pagesize=2&offset=2",
        "https://example.com?pagesize=2&offset=3",
    ]


def test_fetch_pages_raises_when_hkma_reports_failure():
    """success false raises HkmaApiError with HKMA's own code and message."""
    session = FakeSession([fake_response(body=ERROR_PAGE)])
    client = HttpClient(session=session, sleep=None)

    with pytest.raises(HkmaApiError) as exc_info:
        fetch_pages(client=client, url="https://example.com", pagesize=1000)

    # The code stays a string, as HKMA sends it.
    assert exc_info.value.err_code == "9999"
    assert exc_info.value.err_msg == "System error"
    assert str(exc_info.value) == "Error 9999 from https://example.com: System error"


def test_fetch_pages_raises_when_pages_never_end():
    """An API that never sends an empty page raises instead of looping forever."""
    session = FakeSession(
        [
            fake_response(body=PAGE),
            fake_response(body=PAGE),
            fake_response(body=PAGE),
        ]
    )

    client = HttpClient(session=session, sleep=None)

    with pytest.raises(TooManyPagesError) as exc_info:
        fetch_pages(client=client, url="https://example.com", pagesize=1000, max_pages=3)

    assert exc_info.value.max_pages == 3
    assert len(session.calls) == 3


def test_fetch_pages_sends_segment_on_every_request():
    """The segment is in the URL of every request, not only the first."""
    session = FakeSession([fake_response(body=PAGE), fake_response(body=EMPTY_PAGE)])

    client = HttpClient(session=session, sleep=None)

    fetch_pages(client=client, url="https://example.com", segment="hibor.fixing", pagesize=1000)

    assert [call["url"] for call in session.calls] == [
            "https://example.com?segment=hibor.fixing&pagesize=1000&offset=0",
            "https://example.com?segment=hibor.fixing&pagesize=1000&offset=1",
        ]


@pytest.mark.parametrize("segment", ["", "hiborfixing"])
def test_fetch_pages_rejects_unknown_segment(segment):
    """An unknown segment raises ValueError before any request is sent."""
    session = FakeSession([fake_response(body=PAGE), fake_response(body=EMPTY_PAGE)])
    client = HttpClient(session=session, sleep=None)

    with pytest.raises(ValueError) as exc_info:
        fetch_pages(client=client, url="https://example.com", pagesize=1000, segment=segment)

    assert session.calls == []
    assert (
        str(exc_info.value) == f"Invalid segment {segment!r}: expected one of hibor.fixing, honia"
    )
