"""Public interface of conformance checking: reference models (ADR-0044) and checks (ADR-0046).

A document is read by the engine off the event loop, refused with the rule that it breaks, or
stored once: the same content is the same model, under the name it was first given. A stored model
is immutable, and leaves only while no result and no live job names it.

A check of a dataset against a model is a job of the worker. Identical requests share one job, and a
request whose result is stored already is answered with the job of that result. A stored result is
immutable, and every total of it is a stored column: nothing is counted per request.

Every read runs under ``PULSE_PROVENANCE_TIMEOUT_MS`` (this transaction only). No error and no log
line of this module holds a submitted value, an activity name or a case ID.
"""

import hashlib
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus

import structlog
from fastapi.concurrency import run_in_threadpool
from psycopg.errors import QueryCanceled
from sqlalchemy import ColumnElement, func, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from pulse.config import Settings
from pulse.errors import PulseError
from pulse.leasing import JobQueue
from pulse.modules.conformance.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    SCHEMA_VERSION,
    Model,
    ModelLimits,
    ModelRefused,
    read_document,
)
from pulse.modules.conformance.identity import budgets_of_settings, cache_key_of, result_id_for
from pulse.modules.conformance.models import (
    ConformanceJob,
    ConformanceResult,
    ConformanceStatus,
    ReferenceModel,
)
from pulse.modules.event_logs import service as event_logs

__all__ = [
    "REFERENCE_MODEL_NAMESPACE",
    "ConformanceJobNotFoundError",
    "ConformanceResultNotFoundError",
    "DatasetTooLargeError",
    "InvalidConformanceRequestError",
    "ModelDetail",
    "ModelUsage",
    "ReferenceModelInUseError",
    "ReferenceModelNotFoundError",
    "ReferenceModelNotValidError",
    "StoredResult",
    "current",
    "delete_model",
    "get_job",
    "get_model",
    "get_result",
    "import_model",
    "list_models",
    "list_results_of_dataset",
    "list_results_of_model",
    "model_id_for",
    "outcome_id_of",
    "request_check",
]

logger = structlog.get_logger("pulse.conformance")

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


class ConformanceJobNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Conformance job not found"
    code = "conformance-job-not-found"


class ConformanceResultNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Conformance result not found"
    code = "conformance-result-not-found"


class DatasetTooLargeError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Dataset exceeds the conformance limit"
    code = "dataset-too-large"


class InvalidConformanceRequestError(PulseError):
    """The detail says which rule was broken, never what was submitted."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Invalid conformance request"
    code = "invalid-conformance-request"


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


@dataclass(frozen=True)
class StoredResult:
    """A stored result, with the label of its model."""

    result: ConformanceResult
    model_name: str


def model_id_for(checksum: str) -> uuid.UUID:
    return uuid.uuid5(REFERENCE_MODEL_NAMESPACE, checksum)


def outcome_id_of(job: ConformanceJob) -> uuid.UUID | None:
    """The stored result of a completed job: the UUIDv5 of its cache key."""
    if job.status is not ConformanceStatus.COMPLETED:
        return None
    return result_id_for(job.cache_key)


def current(result: ConformanceResult) -> bool:
    """Whether the result comes from the version that this code computes."""
    return (
        result.algorithm == ALGORITHM
        and result.algorithm_version == ALGORITHM_VERSION
        and result.schema_version == SCHEMA_VERSION
    )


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
    """How many stored results, and how many pending or running jobs, name the model."""
    results = await session.scalar(
        select(func.count())
        .select_from(ConformanceResult)
        .where(ConformanceResult.model_id == model_id)
    )
    live_jobs = await session.scalar(
        select(func.count())
        .select_from(ConformanceJob)
        .where(
            ConformanceJob.model_id == model_id,
            ConformanceJob.status.in_([ConformanceStatus.PENDING, ConformanceStatus.RUNNING]),
        )
    )
    return ModelUsage(results=results or 0, live_jobs=live_jobs or 0)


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


def _no_model(model_id: uuid.UUID) -> ReferenceModelNotFoundError:
    return ReferenceModelNotFoundError(f"No reference model with id {model_id}.")


async def _model(
    session: AsyncSession, model_id: uuid.UUID, *, for_update: bool = False
) -> ReferenceModel:
    """The stored model, or 404. Call inside ``_bounded``."""
    found = await session.get(ReferenceModel, model_id, with_for_update=for_update)
    if found is None:
        raise _no_model(model_id)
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
    """Delete a model that nothing names. The row is locked first, so that nothing can start to
    name it between the check and the deletion: the request of a check locks the same row before
    it adds a job, and publishing a result locks it before it adds the result."""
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


# --- checks ----------------------------------------------------------------------------------


async def request_check(
    session: AsyncSession,
    settings: Settings,
    queue: JobQueue,
    dataset_id: uuid.UUID,
    model_id: uuid.UUID,
) -> tuple[ConformanceJob, bool]:
    """The job of this check, created if needed; (job, created).

    Identical concurrent requests share one job (a partial unique index on the cache key), and a
    completed job stays the answer for its inputs. A failed job does not block a new request. The
    model row is locked in the transaction that inserts the job, so a job cannot appear while its
    model is being deleted.
    """
    identity = await event_logs.get_dataset_identity(session, dataset_id)
    if identity.event_count > settings.conformance_max_events:
        raise DatasetTooLargeError(
            f"The dataset has {identity.event_count} events; the limit is "
            f"{settings.conformance_max_events}."
        )
    fingerprint = identity.fingerprint()
    budgets = budgets_of_settings(settings)
    for _ in range(3):  # a live job can fail between our insert and our read
        job_id = uuid.uuid4()
        try:
            async with _bounded(session, settings.provenance_timeout_ms):
                checksum = await session.scalar(
                    select(ReferenceModel.checksum)
                    .where(ReferenceModel.id == model_id)
                    .with_for_update(read=True, key_share=True)
                )
                if checksum is None:
                    raise _no_model(model_id)
                key = cache_key_of(fingerprint, checksum, budgets)
                inserted = await session.scalar(
                    pg_insert(ConformanceJob)
                    .values(
                        id=job_id,
                        dataset_id=dataset_id,
                        model_id=model_id,
                        model_checksum=checksum,
                        status=ConformanceStatus.PENDING,
                        cache_key=key,
                        dataset_fingerprint=fingerprint,
                        algorithm=ALGORITHM,
                        algorithm_version=ALGORITHM_VERSION,
                        config=budgets.config(),
                        attempts=0,
                    )
                    .on_conflict_do_nothing(
                        index_elements=[ConformanceJob.cache_key],
                        index_where=text("status <> 'failed'"),
                    )
                    .returning(ConformanceJob.id)
                )
                await session.commit()
        except IntegrityError:
            await session.rollback()
            # 404 when the dataset was deleted after its identity was read.
            await event_logs.get_dataset_identity(session, dataset_id)
            raise
        if inserted is not None:
            try:
                await run_in_threadpool(queue.enqueue, job_id)
            except Exception:  # broker down: the reconciler hands the job over later
                logger.warning("conformance.enqueue_deferred", job_id=str(job_id), exc_info=True)
            return await get_job(session, job_id, settings.provenance_timeout_ms), True
        async with _bounded(session, settings.provenance_timeout_ms):
            existing = await session.scalar(
                select(ConformanceJob).where(
                    ConformanceJob.cache_key == key,
                    ConformanceJob.status != ConformanceStatus.FAILED,
                )
            )
        if existing is not None:
            return existing, False
        await session.commit()
    msg = "could not settle on a conformance job"
    raise RuntimeError(msg)


async def get_job(session: AsyncSession, job_id: uuid.UUID, timeout_ms: int) -> ConformanceJob:
    async with _bounded(session, timeout_ms):
        job = await session.get(ConformanceJob, job_id)
    if job is None:
        raise ConformanceJobNotFoundError(f"No conformance job with id {job_id}.")
    return job


async def get_result(session: AsyncSession, result_id: uuid.UUID, timeout_ms: int) -> StoredResult:
    async with _bounded(session, timeout_ms):
        found = (
            await session.execute(
                select(ConformanceResult, ReferenceModel.name)
                .join(ReferenceModel, ReferenceModel.id == ConformanceResult.model_id)
                .where(ConformanceResult.id == result_id)
            )
        ).one_or_none()
    if found is None:
        raise ConformanceResultNotFoundError(f"No conformance result with id {result_id}.")
    return StoredResult(found[0], found[1])


async def _results(
    session: AsyncSession,
    owned: ColumnElement[bool],
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
) -> tuple[list[StoredResult], tuple[datetime, uuid.UUID] | None]:
    """The results that ``owned`` selects, newest first, then by ID: a total order. Call inside
    ``_bounded``."""
    query = (
        select(ConformanceResult, ReferenceModel.name)
        .join(ReferenceModel, ReferenceModel.id == ConformanceResult.model_id)
        .where(owned)
    )
    if after is not None:
        query = query.where(tuple_(ConformanceResult.created_at, ConformanceResult.id) < after)
    ordered = query.order_by(ConformanceResult.created_at.desc(), ConformanceResult.id.desc())
    rows = (await session.execute(ordered.limit(limit + 1))).all()
    page = [StoredResult(result, name) for result, name in rows[:limit]]
    if len(rows) > limit and page:
        return page, (page[-1].result.created_at, page[-1].result.id)
    return page, None


async def list_results_of_dataset(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int,
) -> tuple[list[StoredResult], tuple[datetime, uuid.UUID] | None]:
    async with _bounded(session, timeout_ms):
        await event_logs.get_dataset(session, dataset_id)  # 404 for no published dataset
        return await _results(session, ConformanceResult.dataset_id == dataset_id, after, limit)


async def list_results_of_model(
    session: AsyncSession,
    model_id: uuid.UUID,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int,
) -> tuple[list[StoredResult], tuple[datetime, uuid.UUID] | None]:
    async with _bounded(session, timeout_ms):
        await _model(session, model_id)
        return await _results(session, ConformanceResult.model_id == model_id, after, limit)
