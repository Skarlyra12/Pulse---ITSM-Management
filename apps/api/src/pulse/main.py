"""ASGI application factory.

Serve with ``uvicorn --factory pulse.main:create_app``. Importing this module has no
side effects: settings are read, and logging is configured, only when an app is built.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

import structlog
from fastapi import FastAPI
from redis.asyncio import Redis

from pulse import __version__, health, pseudonyms
from pulse.celery_app import create_celery_app
from pulse.config import ConfigurationError, ResourceNames, Settings, get_settings
from pulse.database import create_engine, create_sessionmaker
from pulse.errors import PROBLEM_RESPONSES, document_problem_responses, install_error_handlers
from pulse.http_limits import BodySizeLimitMiddleware
from pulse.modules.analytics.api import router as analytics_router
from pulse.modules.conformance.api import router as conformance_router
from pulse.modules.discovery.api import router as discovery_router
from pulse.modules.event_logs.api import router as datasets_router
from pulse.modules.ingestion.api import router as ingestion_router
from pulse.modules.ingestion.service import PREVIEW_MAX_BYTES
from pulse.modules.organization.api import router as organization_router
from pulse.modules.variants.api import router as variants_router
from pulse.observability import RequestContextMiddleware, configure_logging
from pulse.write_guard import WriteGuardMiddleware

DEFAULT_BODY_LIMIT = 1024 * 1024
MULTIPART_OVERHEAD = 128 * 1024  # options field (up to 64 KiB) + boundaries and headers


def body_limit(settings: Settings, method: str, path: str) -> int:
    """Largest request body each route accepts; everything else gets 1 MiB."""
    del method
    if path == "/api/v1/ingestions":
        return settings.max_upload_bytes + MULTIPART_OVERHEAD
    if path == "/api/v1/ingestions/preview":
        return PREVIEW_MAX_BYTES + MULTIPART_OVERHEAD
    if path == "/api/v1/reference-models":
        return settings.reference_model_max_bytes  # rule 1 of ADR-0044
    if path == "/api/v1/sla-rules":
        return settings.sla_rule_max_bytes  # rule 1 of ADR-0049
    return DEFAULT_BODY_LIMIT


logger = structlog.get_logger("pulse")

DESCRIPTION = """\
Pulse turns event logs into process models you can check.
Every metric it reports is computed deterministically from source events.

Errors use [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) Problem Details
(`application/problem+json`). The one non-error 503 is `GET /health/ready`, which
returns its readiness report. Every response carries an `X-Request-ID` header.
"""


def require_pseudonym_key(settings: Settings) -> None:
    """Refuse to start an API that would have to show pseudonyms without a key for them.

    Checked here and not when the settings are loaded: only the API presents resources, so
    the worker, the scheduler and the migration start without the key (ADR-0048).
    """
    if settings.resource_names is not ResourceNames.PSEUDONYMISED:
        return
    key = settings.resource_pseudonym_key
    if key is None or len(key.get_secret_value()) < pseudonyms.MIN_KEY_LENGTH:
        msg = (
            "Invalid configuration. PULSE_RESOURCE_PSEUDONYM_KEY: at least "
            f"{pseudonyms.MIN_KEY_LENGTH} characters are required when PULSE_RESOURCE_NAMES "
            "is 'pseudonymised'"
        )
        raise ConfigurationError(msg)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    require_pseudonym_key(settings)
    configure_logging(level=settings.log_level, log_format=settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        redis = Redis.from_url(str(settings.redis_url))
        app.state.sessionmaker = create_sessionmaker(engine)
        app.state.celery = create_celery_app(settings)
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
        license_info={"name": "Apache-2.0", "identifier": "Apache-2.0"},
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        responses=PROBLEM_RESPONSES,
        lifespan=lifespan,
    )
    app.state.settings = settings
    # Added innermost first: request context wraps the write guard, which wraps body limits.
    app.add_middleware(BodySizeLimitMiddleware, limit_for=partial(body_limit, settings))
    app.add_middleware(WriteGuardMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(pseudonyms.router)
    app.include_router(datasets_router)
    app.include_router(ingestion_router)
    app.include_router(discovery_router)
    app.include_router(analytics_router)
    app.include_router(variants_router)
    app.include_router(conformance_router)
    app.include_router(organization_router)
    document_problem_responses(app)
    return app
