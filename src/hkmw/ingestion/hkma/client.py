"""Client for the HKMA public API."""

import json
from urllib.parse import urlencode

from hkmw.common.errors import HkmaApiError, TooManyPagesError

# Most pages fetched in one call, so a bug in the API (such as an ignored
# offset) cannot loop until the Lambda is killed. The full history takes 8
# requests at 1000 rows per page, and grows by about 250 rows a year.
MAX_PAGES = 20

# Datasets of the HIBOR endpoint, chosen with its "segment" parameter. HKMA
# answers an unknown segment with HTTP 200 and its default data, not an error,
# so a typo has to be caught here. "hibor" is left out: it stopped in 2013.
VALID_SEGMENTS = frozenset({"hibor.fixing", "honia"})


def fetch_pages(client, url, pagesize, max_pages=MAX_PAGES, segment=None):
    """Fetch every page of an HKMA dataset and return the raw bodies.

    The bodies are returned untouched, so they can be stored as they are and
    parsed again later if the parsing code turns out to have a bug.

    Args:
        client: ``HttpClient`` used to send the requests.
        url: Endpoint address, without a query string.
        pagesize: Number of rows to ask for per page. HKMA documents a maximum
            of 1000.
        max_pages: Most requests to send, counting the final empty page.
            Defaults to ``MAX_PAGES``.
        segment: One of ``VALID_SEGMENTS``, for an endpoint that holds several
            datasets. None, the default, sends no segment at all.

    Returns:
        A list of raw response bodies, as bytes, one per page, in the order HKMA
        sent them. The final empty page is left out.

    Raises:
        ValueError: If ``segment`` is not in ``VALID_SEGMENTS``. Raised before
            any request is sent.
        HkmaApiError: If HKMA reports a failure in the body of an HTTP 200.
        TooManyPagesError: If no empty page came within ``max_pages`` requests.
        HttpClientError: If a request fails; raised by ``client``.
        KeyError: If HKMA reports a success but the body has no ``result`` or
            ``records``, which means the format of the API changed.
    """

    # None is allowed: it means the endpoint has no segment. An empty string is
    # not, because it is a mistake of the caller.
    if segment is not None and segment not in VALID_SEGMENTS:
        allowed = ", ".join(sorted(VALID_SEGMENTS))
        raise ValueError(f"Invalid segment {segment!r}: expected one of {allowed}")

    offset = 0
    pages = []

    # HKMA never gives the total number of rows (datasize only counts the
    # current page), so the number of pages is unknown until an empty one comes.
    for _ in range(max_pages):

        params = {}
        if segment is not None:
            params["segment"] = segment
            
        params["pagesize"] = pagesize
        params["offset"] =  offset

        encoded_url = urlencode(params)

        body = client.get(f"{url}?{encoded_url}")
        data = json.loads(body)
        header = data.get("header", {})

        # Checked before the records: a failure can come with an empty list,
        # which would look like the last page and silently lose the rest.
        if not header.get("success"):
            raise HkmaApiError(
                err_code=header.get("err_code"), err_msg=header.get("err_msg"), url=url
            )

        records = data["result"]["records"]

        # Stop on an empty page, not on a short one: if HKMA ever caps pagesize,
        # a short page would not mean the end of the data.
        if not records:
            return pages

        # Keep the raw body, not the parsed records, which only serve to count.
        pages.append(body)

        # Move by the rows received, not by pagesize, so a page shorter than
        # requested does not make the next request skip rows.
        offset += len(records)

    # Only reached when no empty page came: the return above leaves the function.
    # Raise rather than return the pages, which would look like the full history.
    raise TooManyPagesError(url=url, max_pages=max_pages)
