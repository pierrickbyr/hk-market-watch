"""HTTP client used by the ingestion code to call public data APIs."""

import requests

from hkmw.common.errors import (
    NetworkError,
    PermanentHttpError,
    RateLimitedError,
    TransientHttpError,
)

# Client errors that retrying will never fix: the client fails fast on them.
PERMANENT_STATUS_CODES = frozenset({400, 401, 403, 404, 408})

# Server errors that often go away on their own, so a retry can succeed.
# 501 (Not Implemented) and 505 are left out: retrying them never helps.
RETRYABLE_STATUS_CODES = frozenset({500, 502, 503, 504})

# Network failures where the server never answered: a timeout, or a connection
# that could not be opened or was cut. Retrying can succeed. Other requests
# exceptions (bad URL, missing schema) are bugs and escape unchanged.
# A tuple, because that is what an except clause accepts.
RETRYABLE_EXCEPTIONS = (requests.Timeout, requests.ConnectionError)

# Seconds to wait for the server, as requests' (connect, read) tuple: 3 s to
# open the connection, then 10 s between bytes of the answer. requests has no
# default timeout, so without one a silent server would hang the Lambda.
# Worst case per call: 4 attempts x 13 s + up to 3 x 10 s of Retry-After = 82 s,
# so the ingestion Lambda timeout must be set above that (Terraform, later).
DEFAULT_TIMEOUT = (3, 10)

# Pause before each retry, in seconds. Its length sets the number of retries:
# three delays means one attempt plus three retries, four calls in total.
BACKOFF_DELAYS = (1, 2, 4)

# Rate limiting: the server answers 429 and may say how long to wait.
RATE_LIMITED_STATUS_CODE = 429

# Longest Retry-After the client accepts to sleep, in seconds. Above it the
# client gives up at once, so a long wait cannot exceed the Lambda timeout.
MAX_RETRY_AFTER = 10


class HttpClient:
    """Thin wrapper around a requests-like session.

    The session and the sleep function are injected so tests can replace
    them with fakes and run without network access or real waiting.

    The timeout is set once, here, and applied to every call: callers cannot
    forget it or pick a value that breaks the Lambda time budget.

    Args:
        session: Object with a ``get(url=..., timeout=...)`` method that
            returns a ``requests.Response``, such as ``requests.Session``.
        sleep: Function that pauses for a number of seconds, such as
            ``time.sleep``. Called between retries.
        timeout: ``(connect, read)`` timeout in seconds, passed to every call.
            Defaults to ``DEFAULT_TIMEOUT``.
    """

    def __init__(self, session, sleep, timeout: tuple[float, float] = DEFAULT_TIMEOUT):
        self.session = session
        self.sleep = sleep
        self.timeout = timeout

    def get(self, url: str):
        """Send a GET request and return the response body.

        Server errors in ``RETRYABLE_STATUS_CODES`` are retried, with a pause
        from ``BACKOFF_DELAYS`` before each retry.

        Args:
            url: Address to request.

        Returns:
            The raw response body, as bytes.

        Raises:
            PermanentHttpError: If the server answers a code in
                ``PERMANENT_STATUS_CODES``. It is raised on the first attempt,
                without retrying.
            TransientHttpError: If every attempt got a retryable server error
                or a 429.
            RateLimitedError: If a 429 asks, through Retry-After, for a longer
                wait than ``MAX_RETRY_AFTER``. Raised at once, without sleeping.
            NetworkError: If every attempt timed out or failed to connect.
        """
        max_attempts = len(BACKOFF_DELAYS) + 1

        for attempt in range(max_attempts):
            # The try only wraps the call: any other line that raised one of
            # these exceptions would be a bug, not a network failure.
            try:
                r = self.session.get(url=url, timeout=self.timeout)
            except RETRYABLE_EXCEPTIONS as exc:
                # The server never answered. On the last attempt, give up and
                # keep the requests exception as the cause (from exc), so the
                # logs show the real failure under NetworkError.
                if attempt == max_attempts - 1:
                    raise NetworkError(url=url, attempts=max_attempts) from exc

                # No response means no Retry-After: wait the plain backoff.
                self.sleep(BACKOFF_DELAYS[attempt])

                # Skip the status checks below: there is no response to check,
                # and r would still hold the previous attempt's response.
                continue

            # An error status is an ordinary response, not an exception from
            # the session: the client has to look at the status code itself.
            if r.status_code in PERMANENT_STATUS_CODES:
                raise PermanentHttpError(status_code=r.status_code, url=url)

            is_rate_limited = r.status_code == RATE_LIMITED_STATUS_CODE
            if r.status_code not in RETRYABLE_STATUS_CODES and not is_rate_limited:
                return r.content

            # Checked first: after the last attempt there is no retry left,
            # so there is no delay to compute and no reason to wait.
            if attempt == max_attempts - 1:
                raise TransientHttpError(status_code=r.status_code, url=url, attempts=max_attempts)

            delay = self._retry_delay(r, attempt)

            # The server asks for a longer wait than the Lambda can afford:
            # stop now and report the wait it asked for.
            if is_rate_limited and delay > MAX_RETRY_AFTER:
                raise RateLimitedError(status_code=r.status_code, url=url, retry_after=delay)

            self.sleep(delay)

    def _retry_delay(self, response, attempt: int) -> int:
        """Return how many seconds to wait before the next attempt.

        Uses the server's Retry-After header when it holds a number of seconds,
        and the backoff delay for this attempt otherwise.

        Args:
            response: Response that is about to be retried.
            attempt: Index of the attempt that just failed, starting at 0.

        Returns:
            The delay in seconds.
        """
        retry_after = response.headers.get("Retry-After")

        # No header: the server gave no hint, so use the normal backoff.
        if retry_after is None:
            return BACKOFF_DELAYS[attempt]

        # Header values are strings. Retry-After can also be an HTTP date,
        # which int() rejects: fall back to the backoff rather than crash.
        try:
            return int(retry_after)
        except ValueError:
            return BACKOFF_DELAYS[attempt]
