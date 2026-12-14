"""ASGI application factory.

Serve with ``uvicorn --factory pulse.main:create_app``. Importing this module has no
side effects: settings are read, and logging is configured, only when an app is built.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from redis.asyncio import Redis

from pulse import __version__, health
from pulse.config import Settings, get_settings
from pulse.database import create_engine
from pulse.errors import PROBLEM_RESPONSES, document_problem_responses, install_error_handlers
from pulse.observability import RequestContextMiddleware, configure_logging

logger = structlog.get_logger("pulse")

DESCRIPTION = """\
Pulse turns event logs into process models you can check.
Every metric it reports is computed deterministically from source events.

Errors use [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) Problem Details
(`application/problem+json`). The one non-error 503 is `GET /health/ready`, which
returns its readiness report. Every response carries an `X-Request-ID` header.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        redis = Redis.from_url(str(settings.redis_url))
        app.state.readiness_probes = health.build_probes(
            engine, redis, health.expected_schema_heads()
        )
        logger.info("pulse.startup", version=__version__, environment=settings.environment)
        try:
            yield
        finally:
            await redis.aclose()
            await engine.dispose()
            logger.info("pulse.shutdown")

    app = FastAPI(
        title="Pulse API",
        version=__version__,
        summary="Discover how work actually flows.",
        description=DESCRIPTION,
        license_info={"name": "AGPL-3.0-or-later", "identifier": "AGPL-3.0-or-later"},
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        responses=PROBLEM_RESPONSES,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)
    app.include_router(health.router)
    document_problem_responses(app)
    return app
