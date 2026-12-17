"""Exceptions raised by the HTTP client."""


class HttpClientError(Exception):
    """Base exception for all HTTP client errors."""


class PermanentHttpError(HttpClientError):
    """HTTP error that retrying will not fix, such as a 404.

    The client raises it on the first attempt instead of retrying.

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
