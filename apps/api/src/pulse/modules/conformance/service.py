"""Public interface of conformance checking: reference models (ADR-0044) and checks (ADR-0046).

A document is read by the engine off the event loop, refused with the rule that it breaks, or
stored once: the same content is the same model, under the name it was first given. A stored model
is immutable, and leaves only while no result and no live job names it.

A check of a dataset against a model is a job of the worker. Identical requests share one job, and a
request whose result is stored already is answered with the job of that result. A stored result is
immutable, and every total of it is a stored column: nothing is counted per request.

The lists behind a result are keyset pages of its rows, each in a total order and each as long as
the stored total that it opens. Nothing is counted or computed per request. A form that a budget
left unlisted has no alignment and its cases have no deviation rows.

Every read runs under ``PULSE_PROVENANCE_TIMEOUT_MS`` (this transaction only). No error and no log
line of this module holds a submitted value, an activity name or a case ID.
"""

import hashlib
import uuid
from bisect import bisect_left
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from itertools import accumulate
from typing import Any

import structlog
from fastapi.concurrency import run_in_threadpool
from psycopg.errors import QueryCanceled
from sqlalchemy import ColumnElement, Select, and_, exists, func, or_, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, IntegrityError, NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from pulse.config import Settings
from pulse.errors import PulseError
from pulse.leasing import JobQueue
from pulse.modules.conformance.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    EXTRA,
    MISSING,
    SCHEMA_VERSION,
    SYNCHRONOUS,
    Model,
    ModelLimits,
    ModelRefused,
    read_document,
)
from pulse.modules.conformance.identity import budgets_of_settings, cache_key_of, result_id_for
from pulse.modules.conformance.models import (
    ConformanceActivity,
    ConformanceCase,
    ConformanceDeviation,
    ConformanceForm,
    ConformanceJob,
    ConformanceResult,
    ConformanceStatus,
    ReferenceModel,
)
from pulse.modules.event_logs import service as event_logs

__all__ = [
    "REFERENCE_MODEL_NAMESPACE",
    "AlignmentNotAvailableError",
    "CaseRow",
    "CaseSelection",
    "ConformanceFormNotFoundError",
    "ConformanceJobNotFoundError",
    "ConformanceResultNotFoundError",
    "DatasetTooLargeError",
    "DeviationRow",
    "FormRow",
    "FormSelection",
    "InvalidConformanceRequestError",
    "ModelDetail",
    "ModelUsage",
    "MoveRow",
    "ReferenceModelInUseError",
    "ReferenceModelNotFoundError",
    "ReferenceModelNotValidError",
    "StepRow",
    "StoredResult",
    "UnknownActivityError",
    "current",
    "delete_model",
    "get_form",
    "get_job",
    "get_model",
    "get_result",
    "import_model",
    "list_activities",
    "list_alignment",
    "list_cases",
    "list_deviations",
    "list_form_steps",
    "list_forms",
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

FIRST_STEPS = 30  # names that a reference to a form carries; the rest is paged

_KINDS = {SYNCHRONOUS: "synchronous", EXTRA: "extra", MISSING: "missing"}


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


class ConformanceFormNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Conformance form not found"
    code = "conformance-form-not-found"


class AlignmentNotAvailableError(PulseError):
    """A form without an alignment. The form itself says why (``verdict``, ``not_listed``)."""

    status = HTTPStatus.NOT_FOUND
    title = "Alignment not available"
    code = "alignment-not-available"


class UnknownActivityError(PulseError):
    """The detail holds the number of unknown names, never a name."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Activity not in the result"
    code = "unknown-activity"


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


# --- the lists behind a result ----------------------------------------------------------------


async def _result_exists(session: AsyncSession, result_id: uuid.UUID) -> None:
    """404 for a result that is not stored. Call inside ``_bounded``."""
    found = await session.scalar(
        select(ConformanceResult.id).where(ConformanceResult.id == result_id)
    )
    if found is None:
        raise ConformanceResultNotFoundError(f"No conformance result with id {result_id}.")


@asynccontextmanager
async def _reading(
    session: AsyncSession, result_id: uuid.UUID, timeout_ms: int
) -> AsyncIterator[None]:
    """The statements of one answer about a stored result, under ``_bounded``; 404 for a result
    that is not stored.

    Each statement sees its own snapshot, and a result can leave between two of them with all its
    rows (the deletion of its dataset, in one transaction). So the result is looked up before the
    first read and again after the last: if it is still there, every read saw all of it. If it has
    gone, whatever the reads made of the missing rows, an error or an empty page, is its 404."""
    async with _bounded(session, timeout_ms):
        await _result_exists(session, result_id)
        try:
            yield
        except (LookupError, NoResultFound, PulseError):
            await _result_exists(session, result_id)
            raise
        await _result_exists(session, result_id)


def _no_form(result_id: uuid.UUID, number: int) -> ConformanceFormNotFoundError:
    return ConformanceFormNotFoundError(f"Result {result_id} has no form {number}.")


async def _form_exists(session: AsyncSession, result_id: uuid.UUID, number: int) -> None:
    """404 for a form that the result does not have. Call inside ``_reading``."""
    found = await session.scalar(
        select(ConformanceForm.number).where(
            ConformanceForm.result_id == result_id, ConformanceForm.number == number
        )
    )
    if found is None:
        raise _no_form(result_id, number)


async def _names(session: AsyncSession, result_id: uuid.UUID, numbers: set[int]) -> dict[int, str]:
    """The activity names behind some numbers of one result."""
    if not numbers:
        return {}
    found = await session.execute(
        select(ConformanceActivity.number, ConformanceActivity.activity).where(
            ConformanceActivity.result_id == result_id,
            ConformanceActivity.number.in_(sorted(numbers)),
        )
    )
    return {row.number: row.activity for row in found.all()}


def _parameters_fit(
    verdict: str | None,
    *,
    reason: str | None,
    may_be_incomplete: bool | None,
    not_listed: str | None,
) -> None:
    """Refuse a parameter that no case or form of the given verdict can have. The message names
    the rule, never a submitted value."""
    if reason is not None and verdict not in (None, "undetermined"):
        raise InvalidConformanceRequestError(
            "`reason` belongs to the verdict `undetermined`: it cannot be combined with another."
        )
    if (may_be_incomplete is not None or not_listed is not None) and verdict not in (
        None,
        "deviating",
    ):
        raise InvalidConformanceRequestError(
            "`may_be_incomplete` and `not_listed` belong to the verdict `deviating`: they cannot "
            "be combined with another."
        )


async def list_activities(
    session: AsyncSession,
    result_id: uuid.UUID,
    *,
    deviating: bool | None,
    in_model: bool | None,
    in_log: bool | None,
    after: int | None,
    limit: int,
    timeout_ms: int,
) -> tuple[Sequence[ConformanceActivity], int | None]:
    """The activities of a result by number (UTF-8 byte order of their names)."""
    activity = ConformanceActivity
    query = select(activity).where(activity.result_id == result_id)
    if deviating is not None:
        deviations = activity.extra + activity.missing
        query = query.where(deviations > 0 if deviating else deviations == 0)
    if in_model is not None:
        query = query.where(activity.in_model.is_(in_model))
    if in_log is not None:
        query = query.where(activity.steps > 0 if in_log else activity.steps == 0)
    if after is not None:
        query = query.where(activity.number > after)
    async with _reading(session, result_id, timeout_ms):
        rows = (await session.scalars(query.order_by(activity.number).limit(limit + 1))).all()
    page = rows[:limit]
    return page, (page[-1].number if len(rows) > limit and page else None)


@dataclass(frozen=True)
class FormRow:
    """A stored form without its alignment, with the first of its steps by name."""

    number: int
    step_count: int
    instants: list[int]
    first_steps: list[str]  # up to FIRST_STEPS names: ``step_count`` says how many there are
    cases: int
    order_dependent: bool
    verdict: str
    reason: str | None
    limit_scope: str | None
    may_be_incomplete: bool | None
    pairs: int | None
    cost: int | None
    not_listed: str | None


_FORM_COLUMNS = (
    ConformanceForm.number,
    ConformanceForm.step_count,
    ConformanceForm.instants,
    ConformanceForm.steps[1:FIRST_STEPS].label("first_steps"),
    ConformanceForm.cases,
    ConformanceForm.order_dependent,
    ConformanceForm.verdict,
    ConformanceForm.reason,
    ConformanceForm.limit_scope,
    ConformanceForm.may_be_incomplete,
    ConformanceForm.pairs,
    ConformanceForm.cost,
    ConformanceForm.not_listed,
)


async def _form_rows(
    session: AsyncSession, result_id: uuid.UUID, found: Sequence[Any]
) -> list[FormRow]:
    """Rows of ``_FORM_COLUMNS`` with their steps named. Call inside ``_reading``."""
    names = await _names(session, result_id, {step for row in found for step in row.first_steps})
    return [
        FormRow(
            number=row.number,
            step_count=row.step_count,
            instants=row.instants,
            first_steps=[names[step] for step in row.first_steps],
            cases=row.cases,
            order_dependent=row.order_dependent,
            verdict=row.verdict,
            reason=row.reason,
            limit_scope=row.limit_scope,
            may_be_incomplete=row.may_be_incomplete,
            pairs=row.pairs,
            cost=row.cost,
            not_listed=row.not_listed,
        )
        for row in found
    ]


@dataclass(frozen=True)
class FormSelection:
    """Which forms of a result to list. Every member that is set has to hold: *and*."""

    verdict: str | None = None
    reason: str | None = None
    limit_scope: str | None = None
    may_be_incomplete: bool | None = None
    not_listed: str | None = None
    order_dependent: bool | None = None


async def list_forms(
    session: AsyncSession,
    result_id: uuid.UUID,
    selection: FormSelection,
    *,
    after: tuple[int, int] | None,
    limit: int,
    timeout_ms: int,
) -> tuple[list[FormRow], tuple[int, int] | None]:
    """Forms in budget order: most cases first, then by number (ADR-0046)."""
    _parameters_fit(
        selection.verdict,
        reason=selection.reason,
        may_be_incomplete=selection.may_be_incomplete,
        not_listed=selection.not_listed,
    )
    form = ConformanceForm
    query = select(*_FORM_COLUMNS).where(form.result_id == result_id)
    for column, wanted in (
        (form.verdict, selection.verdict),
        (form.reason, selection.reason),
        (form.limit_scope, selection.limit_scope),
        (form.not_listed, selection.not_listed),
    ):
        if wanted is not None:
            query = query.where(column == wanted)
    if selection.may_be_incomplete is not None:
        query = query.where(form.may_be_incomplete.is_(selection.may_be_incomplete))
    if selection.order_dependent is not None:
        query = query.where(form.order_dependent.is_(selection.order_dependent))
    if after is not None:
        cases, number = after
        query = query.where(
            or_(form.cases < cases, and_(form.cases == cases, form.number > number))
        )
    ordered = query.order_by(form.cases.desc(), form.number).limit(limit + 1)
    async with _reading(session, result_id, timeout_ms):
        rows = (await session.execute(ordered)).all()
        page = await _form_rows(session, result_id, rows[:limit])
    return page, ((page[-1].cases, page[-1].number) if len(rows) > limit and page else None)


async def _forms_by_number(
    session: AsyncSession, result_id: uuid.UUID, numbers: set[int]
) -> dict[int, FormRow]:
    if not numbers:
        return {}
    rows = await session.execute(
        select(*_FORM_COLUMNS).where(
            ConformanceForm.result_id == result_id, ConformanceForm.number.in_(sorted(numbers))
        )
    )
    return {row.number: row for row in await _form_rows(session, result_id, rows.all())}


async def get_form(
    session: AsyncSession, result_id: uuid.UUID, number: int, timeout_ms: int
) -> FormRow:
    async with _reading(session, result_id, timeout_ms):
        found = await _forms_by_number(session, result_id, {number})
    if number not in found:
        raise _no_form(result_id, number)
    return found[number]


@dataclass(frozen=True)
class StepRow:
    place: int  # in the form's steps, from 1
    instant: int  # of the form, from 1
    activity: str


def _instant_of(ends: list[int], place: int) -> int:
    """The instant, from 1, that holds the step at ``place``; ``ends`` are the running sums of
    the sizes of the instants."""
    return bisect_left(ends, place) + 1


async def list_form_steps(
    session: AsyncSession,
    result_id: uuid.UUID,
    number: int,
    *,
    after: int,
    limit: int,
    timeout_ms: int,
) -> tuple[list[StepRow], int | None]:
    """A form's steps, instant by instant, from the place after ``after`` (0 for the first)."""
    form = ConformanceForm
    mine = and_(form.result_id == result_id, form.number == number)
    async with _reading(session, result_id, timeout_ms):
        step_count = await session.scalar(select(form.step_count).where(mine))
        if step_count is None:
            raise _no_form(result_id, number)
        if after >= step_count:  # also keeps the slice inside what an array index can hold
            return [], None
        found = (
            await session.execute(
                select(
                    form.instants,
                    form.steps[after + 1 : min(after + limit, step_count)].label("steps"),
                ).where(mine)
            )
        ).one()
        names = await _names(session, result_id, set(found.steps))
    ends = list(accumulate(found.instants))
    page = [
        StepRow(place=place, instant=_instant_of(ends, place), activity=names[step])
        for place, step in enumerate(found.steps, start=after + 1)
    ]
    return page, (page[-1].place if page and page[-1].place < step_count else None)


@dataclass(frozen=True)
class MoveRow:
    place: int  # among all moves of the alignment, from 1
    kind: str
    activity: str
    instant: int | None  # of the step that the move reads; a missing move reads none


async def list_alignment(
    session: AsyncSession,
    result_id: uuid.UUID,
    number: int,
    *,
    after: int,
    limit: int,
    timeout_ms: int,
) -> tuple[list[MoveRow], int | None]:
    """The canonical alignment of a deviating form that has one, move by move."""
    form = ConformanceForm
    async with _reading(session, result_id, timeout_ms):
        found = (
            await session.execute(
                select(form.instants, form.move_kinds, form.move_activities).where(
                    form.result_id == result_id, form.number == number
                )
            )
        ).one_or_none()
        if found is None:
            raise _no_form(result_id, number)
        if found.move_kinds is None or found.move_activities is None:
            raise AlignmentNotAvailableError(
                f"Form {number} of result {result_id} has no alignment; the form says why."
            )
        kinds = found.move_kinds[after : after + limit]
        activities = found.move_activities[after : after + limit]
        names = await _names(session, result_id, set(activities))
    # The moves that read a step read them in the order of the instants.
    ends = list(accumulate(found.instants))
    read = sum(1 for kind in found.move_kinds[:after] if kind != MISSING)
    page = []
    for place, (kind, activity) in enumerate(zip(kinds, activities, strict=True), start=after + 1):
        instant = None
        if kind != MISSING:
            read += 1
            instant = _instant_of(ends, read)
        page.append(MoveRow(place, _KINDS[kind], names[activity], instant))
    more = after + len(page) < len(found.move_kinds)
    return page, (page[-1].place if page and more else None)


@dataclass(frozen=True)
class CaseSelection:
    """Which cases of a result to list. Every member that is set has to hold: *and*. ``verdict``
    ``without_steps`` selects the cases that have none; ``activity`` and ``kind`` go together."""

    case_id: str | None = None
    verdict: str | None = None
    reason: str | None = None
    limit_scope: str | None = None
    may_be_incomplete: bool | None = None
    not_listed: str | None = None
    with_other_events: bool | None = None
    form: int | None = None
    activity: str | None = None
    kind: str | None = None


@dataclass(frozen=True)
class CaseRow:
    case_id: str
    form: FormRow | None  # None: the case has no step
    verdict: str | None
    reason: str | None
    limit_scope: str | None
    may_be_incomplete: bool | None
    other_events: int


def _cases_query(result_id: uuid.UUID, selection: CaseSelection) -> Select[*tuple[Any, ...]]:
    """The case rows that a selection keeps, without its activity. A parameter that only one
    verdict can have also asks for that verdict, which is what the index by verdict reads."""
    case = ConformanceCase
    query: Select[*tuple[Any, ...]] = select(
        case.case_id,
        case.form_number,
        case.verdict,
        case.reason,
        case.limit_scope,
        case.may_be_incomplete,
        case.other_events,
    ).where(case.result_id == result_id)
    if selection.case_id is not None:
        query = query.where(case.case_id == selection.case_id)
    if selection.verdict == "without_steps":
        query = query.where(case.verdict.is_(None))
    elif selection.verdict is not None:
        query = query.where(case.verdict == selection.verdict)
    if selection.reason is not None:
        query = query.where(case.verdict == "undetermined", case.reason == selection.reason)
    if selection.limit_scope is not None:
        query = query.where(
            case.verdict == "undetermined", case.limit_scope == selection.limit_scope
        )
    if selection.may_be_incomplete is not None:
        query = query.where(
            case.verdict == "deviating",
            case.may_be_incomplete.is_(selection.may_be_incomplete),
        )
    if selection.not_listed is not None:
        query = query.join(
            ConformanceForm,
            and_(
                ConformanceForm.result_id == case.result_id,
                ConformanceForm.number == case.form_number,
            ),
        ).where(case.verdict == "deviating", ConformanceForm.not_listed == selection.not_listed)
    if selection.with_other_events is not None:
        query = query.where(
            case.other_events > 0 if selection.with_other_events else case.other_events == 0
        )
    if selection.form is not None:
        query = query.where(case.form_number == selection.form)
    return query


async def _with_activity(
    session: AsyncSession,
    result_id: uuid.UUID,
    query: Select[*tuple[Any, ...]],
    activity: str,
    kind: str,
) -> Select[*tuple[Any, ...]]:
    """``query`` narrowed to the cases with a deviation of this kind that names this activity."""
    number = await session.scalar(
        select(ConformanceActivity.number).where(
            ConformanceActivity.result_id == result_id, ConformanceActivity.activity == activity
        )
    )
    if number is None:
        raise UnknownActivityError(
            "Unknown activity names given: 1. An activity has to be one of this result."
        )
    deviation = ConformanceDeviation
    return query.where(
        exists().where(
            deviation.result_id == result_id,
            deviation.activity_number == number,
            deviation.kind == kind,
            deviation.case_id == ConformanceCase.case_id,
        )
    )


async def list_cases(
    session: AsyncSession,
    result_id: uuid.UUID,
    selection: CaseSelection,
    *,
    after: str | None,
    limit: int,
    timeout_ms: int,
) -> tuple[list[CaseRow], str | None]:
    """Cases by case ID (UTF-8 byte order), in a total order: the case ID is the key. A case ID
    that the result does not have gives an empty page."""
    if (selection.activity is None) != (selection.kind is None):
        raise InvalidConformanceRequestError("`activity` and `kind` are given together.")
    _parameters_fit(
        selection.verdict,
        reason=selection.reason,
        may_be_incomplete=selection.may_be_incomplete,
        not_listed=selection.not_listed,
    )
    query = _cases_query(result_id, selection)
    if after is not None:
        query = query.where(ConformanceCase.case_id > after)
    async with _reading(session, result_id, timeout_ms):
        if selection.form is not None:
            await _form_exists(session, result_id, selection.form)
        if selection.activity is not None and selection.kind is not None:
            query = await _with_activity(
                session, result_id, query, selection.activity, selection.kind
            )
        rows = (
            await session.execute(query.order_by(ConformanceCase.case_id).limit(limit + 1))
        ).all()
        found = rows[:limit]
        forms = await _forms_by_number(
            session, result_id, {row.form_number for row in found if row.form_number is not None}
        )
    page = [
        CaseRow(
            case_id=row.case_id,
            form=None if row.form_number is None else forms[row.form_number],
            verdict=row.verdict,
            reason=row.reason,
            limit_scope=row.limit_scope,
            may_be_incomplete=row.may_be_incomplete,
            other_events=row.other_events,
        )
        for row in found
    ]
    return page, (page[-1].case_id if len(rows) > limit and page else None)


@dataclass(frozen=True)
class DeviationRow:
    place: int
    kind: str
    activity: str
    record: int | None  # the source position of an extra step
    before_record: int | None
    after_record: int | None


async def list_deviations(
    session: AsyncSession,
    result_id: uuid.UUID,
    case_id: str,
    *,
    after: int | None,
    limit: int,
    timeout_ms: int,
) -> tuple[list[DeviationRow], int | None]:
    """The deviations of one case, by place. Empty for a case that has none, also one that the
    result does not have."""
    deviation = ConformanceDeviation
    query = (
        select(
            deviation.place,
            deviation.kind,
            ConformanceActivity.activity,
            deviation.event,
            deviation.before_event,
            deviation.after_event,
        )
        .join(
            ConformanceActivity,
            and_(
                ConformanceActivity.result_id == deviation.result_id,
                ConformanceActivity.number == deviation.activity_number,
            ),
        )
        .where(deviation.result_id == result_id, deviation.case_id == case_id)
    )
    if after is not None:
        query = query.where(deviation.place > after)
    async with _reading(session, result_id, timeout_ms):
        rows = (await session.execute(query.order_by(deviation.place).limit(limit + 1))).all()
    page = [
        DeviationRow(
            place=row.place,
            kind=row.kind,
            activity=row.activity,
            record=row.event,
            before_record=row.before_event,
            after_record=row.after_event,
        )
        for row in rows[:limit]
    ]
    return page, (page[-1].place if len(rows) > limit and page else None)
