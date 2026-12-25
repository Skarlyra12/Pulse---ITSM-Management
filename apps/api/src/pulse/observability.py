"""Structured logging and per-request correlation.

Every log line, from Pulse code or from libraries using the standard ``logging``
module, goes through one structlog pipeline and carries the ``request_id`` of the
HTTP request that caused it.
"""

import logging
import re
import sys
import time
import uuid
from typing import Final

import structlog
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from structlog.tracebacks import ExceptionDictTransformer

from pulse.config import LogFormat

REQUEST_ID_HEADER: Final = "X-Request-ID"
# Accept caller-supplied IDs (from a proxy or the web tier) only if they are short and
# inert. Anything else is replaced, so it cannot inject content into logs.
_TRUSTED_REQUEST_ID: Final = re.compile(r"[A-Za-z0-9._-]{1,128}")

logger = structlog.get_logger("pulse.http")


def configure_logging(*, level: str, log_format: LogFormat) -> None:
    """Route structlog and stdlib logging through a single renderer on stdout."""
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    renderer: structlog.types.Processor
    final_processors: list[structlog.types.Processor]
    if log_format is LogFormat.JSON:
        renderer = structlog.processors.JSONRenderer()
        # A frame's local variables can hold a submitted document, a case ID or the password
        # of a failed connection, so tracebacks are logged without them (TB-39).
        tracebacks = structlog.processors.ExceptionRenderer(
            ExceptionDictTransformer(show_locals=False)
        )
        final_processors = [tracebacks, renderer]
    else:
        # The default formatter with rich installed prints every frame's local variables.
        renderer = structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)
        final_processors = [renderer]

    structlog.configure(
        processors=[*shared_processors, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                *final_processors,
            ],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    # Uvicorn installs its own handlers; hand its records to the root logger instead.
    # Its access log is replaced by RequestContextMiddleware, which knows the request ID.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.handlers.clear()
    access_logger.propagate = False


def _request_id_from(scope: Scope) -> str:
    for name, value in scope["headers"]:
        if name == b"x-request-id":
            candidate: str = value.decode("latin-1")
            if _TRUSTED_REQUEST_ID.fullmatch(candidate):
                return candidate
            break
    return uuid.uuid4().hex


class RequestContextMiddleware:
    """Assigns a request ID, exposes it in logs and responses, and logs each request.

    Written as plain ASGI middleware so that it adds no buffering or task switching.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _request_id_from(scope)
        # Each request runs in its own task, so context bound here cannot leak into other
        # requests. It is deliberately not cleared on exit: the server logs unhandled
        # exceptions after this middleware returns, and those lines need the ID too.
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        scope.setdefault("state", {})["request_id"] = request_id

        status_code = 500
        started = time.perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            # Orchestrators poll health endpoints every few seconds; successful polls are
            # logged at DEBUG so they do not drown out real traffic.
            is_routine_probe = scope["path"].startswith("/health/") and status_code < 400
            log = logger.debug if is_routine_probe else logger.info
            log(
                "http.request",
                method=scope["method"],
                path=scope["path"],
                status=status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )
