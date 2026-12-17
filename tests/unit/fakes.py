from requests.models import Response


def fake_response(body: bytes | None = None,
                  status_code: int = 200,
                  headers: dict | None = None):
    r = Response()
    r.status_code = status_code

    if body is not None:
        r._content = body

    if headers is not None:
        r.headers.update(headers)

    return r

class FakeSession:
    def __init__(self, scenario):
        self.scenario = iter(scenario)
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append({
            "url": url,
            "timeout": timeout
        })

        try:
            return next(self.scenario)
        except StopIteration:
            raise AssertionError(
                "Scenario exhausted: the customer has called too many times"
            ) from None
