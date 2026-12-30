"""Serve the API of one copy for the browser tests, with a simulated clock.

Run inside sample-auth-api: python <path>/serve_sample.py <port>
/_test/reset rebuilds the app (clean data), /_test/advance?minutes=15 moves the clock forward.
These two paths exist only here, not in the sample repo.
"""
import os
import sys
from urllib.parse import parse_qs

sys.path[0] = os.getcwd()  # `app` must be the sample repo's package, not the project's

import uvicorn  # noqa: E402
from app.main import create_app  # noqa: E402


class Harness:
    def __init__(self):
        self.reset()

    def reset(self):
        self.now = 1_000_000.0
        self.app = create_app(clock=lambda: self.now)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not path.startswith("/_test/"):
            return await self.app(scope, receive, send)
        if path == "/_test/reset":
            self.reset()
        elif path == "/_test/advance":
            self.now += 60 * float(parse_qs(scope["query_string"].decode())["minutes"][0])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


if __name__ == "__main__":
    uvicorn.run(Harness(), host="127.0.0.1", port=int(sys.argv[1]), log_level="error", lifespan="off")
