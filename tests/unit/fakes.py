"""Test doubles that stand in for requests, so unit tests never hit the network."""

from requests.models import Response


def fake_response(body: bytes | None = None, status_code: int = 200, headers: dict | None = None):
    """Build a real ``requests.Response`` without making a request.

    Args:
        body: Raw response body. Left unset when None.
        status_code: HTTP status code of the response.
        headers: Response headers. None means no headers; an empty dict
            also gives no headers.

    Returns:
        A ``requests.Response`` carrying the given body, status and headers.
    """
    r = Response()
    r.status_code = status_code

    if body is not None:
        # requests has no public setter for the body; .content reads _content.
        r._content = body

    if headers is not None:
        r.headers.update(headers)

    return r


class FakeSession:
    """Fake ``requests.Session`` that replays a scripted list of outcomes.

    Each call to ``get`` takes the next item of the scenario and is recorded in
    ``calls``, so a test can check what the client sent. A response item is
    returned; an exception item, such as ``requests.Timeout()``, is raised, the
    way a real session raises when the network fails.

    Args:
        scenario: Ordered responses or exceptions, one per ``get`` call.

    Attributes:
        calls: One dict per ``get`` call, with the ``url`` and ``timeout`` used.
    """

    def __init__(self, scenario):
        self.scenario = iter(scenario)
        self.calls = []

    def get(self, url, timeout=None):
        """Record the call and return the next response of the scenario.

        Args:
            url: Address the client requested.
            timeout: Timeout the client passed.

        Returns:
            The next response in the scenario.

        Raises:
            Exception: The next scenario item, when it is an exception.
            AssertionError: If the client calls more times than the scenario
                has items.
        """
        # Recorded first, so failed attempts are counted too.
        self.calls.append({"url": url, "timeout": timeout})

        # The try only wraps the line that can run out of items, so the
        # StopIteration it catches can only mean "scenario exhausted".
        try:
            item = next(self.scenario)
        except StopIteration:
            raise AssertionError(
                "Scenario exhausted: the client has called too many times"
            ) from None

        # An exception item stands for a network failure: raise it, as a real
        # session would, instead of returning it.
        if isinstance(item, Exception):
            raise item

        return item
