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
    """Fake ``requests.Session`` that replays a scripted list of responses.

    Each call to ``get`` returns the next response of the scenario and is
    recorded in ``calls``, so a test can check what the client sent.

    Args:
        scenario: Ordered responses to return, one per ``get`` call.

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
            AssertionError: If the client calls more times than the scenario
                has responses.
        """
        self.calls.append({"url": url, "timeout": timeout})

        try:
            return next(self.scenario)
        except StopIteration:
            raise AssertionError(
                "Scenario exhausted: the client has called too many times"
            ) from None
