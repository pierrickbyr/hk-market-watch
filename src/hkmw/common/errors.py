"""Exceptions raised by the application: HTTP client, configuration and HKMA API."""


class HttpClientError(Exception):
    """Base exception for all HTTP client errors."""


class PermanentHttpError(HttpClientError):
    """HTTP error that retrying will not fix, such as a 401 or a 404.

    The client raises it on the first attempt, without retrying, for every
    status code in ``PERMANENT_STATUS_CODES``.

    Args:
        status_code: HTTP status code the server returned.
        url: Address that was requested.

    Attributes:
        status_code: HTTP status code the server returned.
        url: Address that was requested.
    """

    def __init__(self, status_code: int, url: str):
        self.status_code = status_code
        self.url = url

        super().__init__(f"Permanent HTTP error {status_code} for {url}")


class TransientHttpError(HttpClientError):
    """HTTP error that may go away later, such as a 503, still failing after every retry.

    The client raises it only once all its attempts are used up, for a status
    code in ``RETRYABLE_STATUS_CODES``.

    Args:
        status_code: HTTP status code of the last attempt.
        url: Address that was requested.
        attempts: Number of calls made before giving up.

    Attributes:
        status_code: HTTP status code of the last attempt.
        url: Address that was requested.
        attempts: Number of calls made before giving up.
    """

    def __init__(self, status_code: int, url: str, attempts: int):
        self.status_code = status_code
        self.url = url
        self.attempts = attempts

        super().__init__(f"Transient HTTP error {status_code} for {url} after {attempts} attempts")


class RateLimitedError(HttpClientError):
    """HTTP 429 whose Retry-After asks for a longer wait than the client accepts.

    The client raises it at once, without sleeping or retrying, when the
    server's Retry-After is above ``MAX_RETRY_AFTER``: waiting that long would
    exceed the Lambda time budget. It inherits from ``HttpClientError``, not
    ``TransientHttpError``, because no retries were made, so ``attempts`` would
    mean nothing here.

    Args:
        status_code: HTTP status code the server returned (429).
        url: Address that was requested.
        retry_after: Seconds the server asked to wait, from Retry-After.

    Attributes:
        status_code: HTTP status code the server returned (429).
        url: Address that was requested.
        retry_after: Seconds the server asked to wait, from Retry-After.
    """

    def __init__(self, status_code: int, url: str, retry_after: int):
        self.status_code = status_code
        self.url = url
        self.retry_after = retry_after

        # Says what the server asked for, so the logs show why the run gave up
        # and when it is worth trying again.
        super().__init__(
            f"Rate limited ({status_code}) for {url}: server asks to retry after {retry_after} s"
        )


class NetworkError(HttpClientError):
    """The server never answered, on every attempt: timeout or connection failure.

    The client retries ``requests.Timeout`` and ``requests.ConnectionError``
    and raises this error once all its attempts are used up. There is no
    status code, because no response ever arrived; the original requests
    exception is kept as ``__cause__``.

    Args:
        url: Address that was requested.
        attempts: Number of calls made before giving up.

    Attributes:
        url: Address that was requested.
        attempts: Number of calls made before giving up.
    """

    def __init__(self, url: str, attempts: int):
        self.url = url
        self.attempts = attempts

        super().__init__(f"Network error for {url}: no answer after {attempts} attempts")


class ConfigError(Exception):
    """Configuration error, such as an invalid LOG_LEVEL.

    Not an HttpClientError: it comes from the environment, not from a request.
    The code that raises it writes the message, so no attributes are needed.
    """


class HkmaApiError(Exception):
    """HKMA answered HTTP 200, but the body says the request failed.

    Not an HttpClientError: the HTTP exchange worked, and the failure is only
    visible in the ``header`` of the JSON body, where ``success`` is false.

    Args:
        err_code: HKMA's own error code, kept as a string ("0000" is a code,
            not a number).
        err_msg: HKMA's own error message.
        url: Address that was requested.

    Attributes:
        err_code: HKMA's own error code.
        err_msg: HKMA's own error message.
        url: Address that was requested.
    """

    def __init__(self, err_code: str, err_msg: str, url: str):
        self.err_code = err_code
        self.err_msg = err_msg
        self.url = url

        super().__init__(f"Error {err_code} from {url}: {err_msg}")


class TooManyPagesError(Exception):
    """HKMA kept sending rows after the maximum number of pages.

    ``fetch_pages`` raises it when no empty page came within ``max_pages``
    requests, for example because the API ignores the offset. The pages already
    fetched are dropped: returning them would look like the full history.

    Args:
        url: Address that was requested, without the query string.
        max_pages: Number of requests made before giving up.

    Attributes:
        url: Address that was requested, without the query string.
        max_pages: Number of requests made before giving up.
    """

    def __init__(self, url: str, max_pages: int):
        self.url = url
        self.max_pages = max_pages

        super().__init__(f"Reach the max pages limit {max_pages} for url: {url}")
