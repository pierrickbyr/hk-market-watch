"""Exceptions raised by the HTTP client."""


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
