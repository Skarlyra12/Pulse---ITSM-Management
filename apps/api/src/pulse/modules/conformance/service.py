"""Public interface of conformance checking (ADR-0044): the reference models.

A document is read by the engine off the event loop, refused with the rule that it breaks, or
stored once: the same content is the same model, under the name it was first given. A stored model
is immutable, and leaves only while no result and no live job names it. Every read runs under
``PULSE_PROVENANCE_TIMEOUT_MS`` (this transaction only). No error and no log line of this module
holds a submitted value.
"""

import hashlib
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus

from fastapi.concurrency import run_in_threadpool
from psycopg.errors import QueryCanceled
from sqlalchemy import select, text, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from pulse.config import Settings
from pulse.errors import PulseError
from pulse.modules.conformance.engine import Model, ModelLimits, ModelRefused, read_document
from pulse.modules.conformance.models import ReferenceModel
from pulse.modules.event_logs import service as event_logs

__all__ = [
    "REFERENCE_MODEL_NAMESPACE",
    "ModelDetail",
    "ModelUsage",
    "ReferenceModelInUseError",
    "ReferenceModelNotFoundError",
    "ReferenceModelNotValidError",
    "delete_model",
    "get_model",
    "import_model",
    "list_models",
    "model_id_for",
]

# The namespace of reference models: a model's ID is the UUIDv5 of its checksum (ADR-0044).
REFERENCE_MODEL_NAMESPACE = uuid.UUID("1f6c9a3e-84b2-4d17-9c5a-7e2b0d46f8a1")


class ReferenceModelNotValidError(PulseError):
    """A document that rules 2 to 11 refuse. The extensions are the engine's answer, which holds
    no submitted value; a member that a rule does not have is null."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Reference model not valid"
    code = "reference-model-not-valid"

    def __init__(self, refused: ModelRefused) -> None:
        super().__init__(
            f"The document is refused by the rule `{refused.rule}`.",
            {
                "rule": refused.rule,
                "limit": refused.limit,
                "exceeded": refused.exceeded,
                "count": refused.count,
                "position": refused.position,
            },
        )


class ReferenceModelNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Reference model not found"
    code = "reference-model-not-found"


class ReferenceModelInUseError(PulseError):
    status = HTTPStatus.CONFLICT
    title = "Reference model in use"
    code = "reference-model-in-use"


@dataclass(frozen=True)
class ModelUsage:
    """What names a model: its stored results, and its jobs that are pending or running."""

    results: int
    live_jobs: int

    @property
    def deletable(self) -> bool:
        return not (self.results or self.live_jobs)


@dataclass(frozen=True)
class ModelDetail:
    model: ReferenceModel
    usage: ModelUsage


def model_id_for(checksum: str) -> uuid.UUID:
    return uuid.uuid5(REFERENCE_MODEL_NAMESPACE, checksum)


@asynccontextmanager
async def _bounded(session: AsyncSession, timeout_ms: int) -> AsyncIterator[None]:
    """Run under the provenance statement timeout (this transaction only), with the same problem
    as the event provenance queries."""
    await session.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))
    try:
        yield
    except DBAPIError as exc:
        if isinstance(exc.orig, QueryCanceled):
            raise event_logs.ProvenanceTimeoutError(
                f"The query was stopped after {timeout_ms} ms."
            ) from exc
        raise


async def _usage(session: AsyncSession, model_id: uuid.UUID) -> ModelUsage:
    """How many stored results and live jobs name the model. No table holds either yet: the two
    queries belong here, and the answers of a read and of a deletion follow from them."""
    return ModelUsage(results=0, live_jobs=0)


def _limits(settings: Settings) -> ModelLimits:
    return ModelLimits(
        max_bytes=settings.reference_model_max_bytes,
        max_blocks=settings.reference_model_max_blocks,
        max_depth=settings.reference_model_max_depth,
        max_states=settings.reference_model_max_states,
        max_field_length=settings.max_field_length,
    )


async def _store(session: AsyncSession, model: Model, submitted_sha256: str) -> bool:
    """Insert the model unless its content is stored already; whether this call stored it."""
    statement = (
        pg_insert(ReferenceModel)
        .values(
            id=model_id_for(model.checksum),
            name=model.name,
            format_version=1,
            document=model.canonical.decode(),
            checksum=model.checksum,
            submitted_sha256=submitted_sha256,
            blocks=model.blocks,
            activities=model.activities,
            states=model.states,
            shortest_run=model.shortest_run,
        )
        .on_conflict_do_nothing()  # the ID follows from the checksum: either names this content
        .returning(ReferenceModel.id)
    )
    try:
        inserted = await session.scalar(statement)
        await session.commit()
    except DBAPIError as exc:
        # The message of this error quotes the statement's values, the name and the document
        # among them, and must not reach the server log.
        state = getattr(exc.orig, "sqlstate", None)
        # Without a SQLSTATE (a lost connection) the driver's error class is what is left to
        # diagnose with: its name only, never its message.
        cause = f"SQLSTATE {state}" if state else f"no SQLSTATE, {type(exc.orig).__name__}"
        msg = f"a reference model could not be stored ({cause})"
        raise RuntimeError(msg) from None
    return inserted is not None


async def import_model(
    session: AsyncSession, settings: Settings, body: bytes
) -> tuple[ModelDetail, bool]:
    """Read a submitted document and store its model once; (model, created).

    The engine's rules are the only ones (ADR-0044). Reading runs off the event loop.
    """
    try:
        model = await run_in_threadpool(read_document, body, _limits(settings))
    except ModelRefused as refused:
        raise ReferenceModelNotValidError(refused) from None
    submitted_sha256 = hashlib.sha256(body).hexdigest()
    for _ in range(3):  # a stored model can be deleted between our insert and our read
        created = await _store(session, model, submitted_sha256)
        async with _bounded(session, settings.provenance_timeout_ms):
            found = await session.get(ReferenceModel, model_id_for(model.checksum))
            if found is not None:
                return ModelDetail(found, await _usage(session, found.id)), created
        await session.commit()
    msg = "could not settle on a reference model"
    raise RuntimeError(msg)


async def _model(
    session: AsyncSession, model_id: uuid.UUID, *, for_update: bool = False
) -> ReferenceModel:
    """The stored model, or 404. Call inside ``_bounded``."""
    found = await session.get(ReferenceModel, model_id, with_for_update=for_update)
    if found is None:
        raise ReferenceModelNotFoundError(f"No reference model with id {model_id}.")
    return found


async def get_model(session: AsyncSession, model_id: uuid.UUID, timeout_ms: int) -> ModelDetail:
    async with _bounded(session, timeout_ms):
        found = await _model(session, model_id)
        return ModelDetail(found, await _usage(session, model_id))


async def list_models(
    session: AsyncSession,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int,
) -> tuple[Sequence[ReferenceModel], tuple[datetime, uuid.UUID] | None]:
    """The models, newest first, then by ID: a total order. Documents are not read."""
    query = select(ReferenceModel).options(defer(ReferenceModel.document, raiseload=True))
    if after is not None:
        query = query.where(tuple_(ReferenceModel.created_at, ReferenceModel.id) < after)
    ordered = query.order_by(ReferenceModel.created_at.desc(), ReferenceModel.id.desc())
    async with _bounded(session, timeout_ms):
        rows = (await session.scalars(ordered.limit(limit + 1))).all()
    page = rows[:limit]
    if len(rows) > limit and page:
        return page, (page[-1].created_at, page[-1].id)
    return page, None


async def delete_model(session: AsyncSession, model_id: uuid.UUID, timeout_ms: int) -> None:
    """Delete a model that nothing names. The row is locked first, so that no result can start to
    name it between the check and the deletion. The lock does not yet do that for a job: the
    request that creates a job must lock the model row."""
    async with _bounded(session, timeout_ms):
        found = await _model(session, model_id, for_update=True)
        usage = await _usage(session, model_id)
        if not usage.deletable:
            raise ReferenceModelInUseError(
                f"The model is named by {usage.results} results and {usage.live_jobs} jobs that "
                "are pending or running.",
                {"results": usage.results, "live_jobs": usage.live_jobs},
            )
        await session.delete(found)
        await session.commit()
