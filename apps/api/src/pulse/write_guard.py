"""The single write guard (ADR-0013).

ASGI middleware in front of every route. Before any of the request body is read it
rejects every state-changing request in demo mode, and, in any mode, state-changing
requests that a browser sends from another site. Routes cannot opt out, and a route
added later is covered without anyone remembering to protect it.
"""

from http import HTTPStatus

from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from pulse.config import Mode, Settings
from pulse.errors import PulseError, pulse_error_response

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class DemoReadOnlyError(PulseError):
    status = HTTPStatus.FORBIDDEN
    title = "Read-only demo"
    code = "demo-read-only"


class CrossOriginWriteError(PulseError):
    status = HTTPStatus.FORBIDDEN
    title = "Cross-origin request refused"
    code = "cross-origin-write"


def _cross_origin(scope: Scope) -> bool:
    """True if a browser sent this request from another site.

    Browsers attach ``Origin`` to every cross-origin POST, including "simple" multipart
    forms that skip CORS preflight. Without accounts (ADR-0013) that would let any web
    page make a visitor's browser upload to a local Pulse. Requests without ``Origin``
    (curl, scripts, the web tier's server-side proxy) are not browser cross-site writes.
    """
    headers: dict[bytes, bytes] = dict(scope["headers"])
    origin = headers.get(b"origin")
    if origin is None:
        return False
    host = headers.get(b"host", b"")
    return origin.split(b"://", 1)[-1] != host


class WriteGuardMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            error: PulseError | None = None
            if self.settings.mode is Mode.DEMO:
                error = DemoReadOnlyError("This is a read-only demo; changes are not accepted.")
            elif _cross_origin(scope):
                error = CrossOriginWriteError("Changes are accepted only from Pulse itself.")
            if error is not None:
                await pulse_error_response(Request(scope), error)(scope, receive, send)
                return
        await self.app(scope, receive, send)
