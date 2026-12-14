"""The single write guard (ADR-0013).

ASGI middleware in front of every route. In demo mode it rejects every state-changing
request before any of the request body is read, so a demo visitor can neither change
data nor make the server receive an upload. Routes cannot opt out, and a route added
later is covered without anyone remembering to protect it.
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


class WriteGuardMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and self.settings.mode is Mode.DEMO
            and scope["method"] not in SAFE_METHODS
        ):
            error = DemoReadOnlyError("This is a read-only demo; changes are not accepted.")
            await pulse_error_response(Request(scope), error)(scope, receive, send)
            return
        await self.app(scope, receive, send)
