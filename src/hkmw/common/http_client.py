class HttpClient:

    def __init__(self, session, sleep):
        self.session = session
        self.sleep = sleep

    def get(self, url: str, timeout: int):
        r = self.session.get(url=url, timeout=timeout)
        return r.content
