"""HTTP client used by the ingestion code to call public data APIs."""

from hkmw.common.errors import PermanentHttpError


class HttpClient:
    """Thin wrapper around a requests-like session.

    The session and the sleep function are injected so tests can replace
    them with fakes and run without network access or real waiting.

    Args:
        session: Object with a ``get(url=..., timeout=...)`` method that
            returns a ``requests.Response``, such as ``requests.Session``.
        sleep: Function that pauses for a number of seconds, such as
            ``time.sleep``. Not used yet; reserved for waiting between retries.
    """

    def __init__(self, session, sleep):
        self.session = session
        self.sleep = sleep

    def get(self, url: str, timeout: int):
        """Send a GET request and return the response body.

        Args:
            url: Address to request.
            timeout: Seconds to wait for the server before giving up.

        Returns:
            The raw response body, as bytes.

        Raises:
            PermanentHttpError: If the server answers 404. It is raised on the
                first attempt, without retrying.
        """
        r = self.session.get(url=url, timeout=timeout)
        error_code = [400, 401, 403, 404, 408]

        # A 404 is an ordinary response, not an exception from the session:
        # the client has to look at the status code itself.
        if r.status_code == 404 or r.status_code in error_code:
            raise PermanentHttpError(r.status_code, url)

        return r.content
