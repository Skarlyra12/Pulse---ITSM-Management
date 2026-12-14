"""Request body limits, enforced before the body is parsed.

Requests that may carry a body (POST, PUT, PATCH) must declare ``Content-Length``. Larger
than the route's limit means 413 before reading starts. The byte count is also enforced
while reading, so a request that understates its length is cut off.
"""

from collections.abc import Callable
from http import HTTPStatus

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from pulse.errors import PulseError, pulse_error_response

BODY_METHODS = frozenset({"POST", "PUT", "PATCH"})


class LengthRequiredError(PulseError):
    status = HTTPStatus.LENGTH_REQUIRED
    title = "Length Required"
    code = "length-required"


class BodyTooLargeError(PulseError):
    status = HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    title = "Request body too large"
    code = "body-too-large"


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, limit_for: Callable[[str, str], int]) -> None:
        self.app = app
        self.limit_for = limit_for

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        method, path = scope["method"], scope["path"]
        limit = self.limit_for(method, path)
        declared = _content_length(scope)
        error: PulseError | None = None
        if method in BODY_METHODS and declared is None:
            error = LengthRequiredError("Send a Content-Length header with this request.")
        elif declared is not None and declared > limit:
            error = BodyTooLargeError(f"This endpoint accepts at most {limit} bytes.")
        if error is not None:
            await pulse_error_response(Request(scope), error)(scope, receive, send)
            return

        received = 0

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLargeError(f"This endpoint accepts at most {limit} bytes.")
            return message

        await self.app(scope, counting_receive, send)


def _content_length(scope: Scope) -> int | None:
    for name, value in scope["headers"]:
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None
