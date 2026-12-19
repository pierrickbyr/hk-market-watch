"""HTTP client used by the ingestion code to call public data APIs."""

from hkmw.common.errors import PermanentHttpError, TransientHttpError

# Client errors that retrying will never fix: the client fails fast on them.
PERMANENT_STATUS_CODES = frozenset({400, 401, 403, 404, 408})

# Server errors that often go away on their own, so a retry can succeed.
# 501 (Not Implemented) and 505 are left out: retrying them never helps.
RETRYABLE_STATUS_CODES = frozenset({500, 502, 503, 504})

# Pause before each retry, in seconds. Its length sets the number of retries:
# three delays means one attempt plus three retries, four calls in total.
BACKOFF_DELAYS = (1, 2, 4)


class HttpClient:
    """Thin wrapper around a requests-like session.

    The session and the sleep function are injected so tests can replace
    them with fakes and run without network access or real waiting.

    Args:
        session: Object with a ``get(url=..., timeout=...)`` method that
            returns a ``requests.Response``, such as ``requests.Session``.
        sleep: Function that pauses for a number of seconds, such as
            ``time.sleep``. Called between retries.
    """

    def __init__(self, session, sleep):
        self.session = session
        self.sleep = sleep

    def get(self, url: str, timeout: int):
        """Send a GET request and return the response body.

        Server errors in ``RETRYABLE_STATUS_CODES`` are retried, with a pause
        from ``BACKOFF_DELAYS`` before each retry.

        Args:
            url: Address to request.
            timeout: Seconds to wait for the server before giving up.

        Returns:
            The raw response body, as bytes.

        Raises:
            PermanentHttpError: If the server answers a code in
                ``PERMANENT_STATUS_CODES``. It is raised on the first attempt,
                without retrying.
            TransientHttpError: If every attempt got a retryable server error.
        """
        max_attempts = len(BACKOFF_DELAYS) + 1

        for attempt in range(max_attempts):
            r = self.session.get(url=url, timeout=timeout)

            # An error status is an ordinary response, not an exception from
            # the session: the client has to look at the status code itself.
            if r.status_code in PERMANENT_STATUS_CODES:
                raise PermanentHttpError(r.status_code, url)

            if r.status_code not in RETRYABLE_STATUS_CODES:
                return r.content

            # Checked before sleeping: after the last attempt there is no
            # retry left, so waiting would only waste Lambda time.
            if attempt == max_attempts - 1:
                raise TransientHttpError(r.status_code, url, attempts=max_attempts)

            self.sleep(BACKOFF_DELAYS[attempt])
