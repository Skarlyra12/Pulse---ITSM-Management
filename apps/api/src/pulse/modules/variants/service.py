"""Public interface of the variant explorer (ADR-0039, ADR-0040).

Requests and reads for the HTTP API: a dataset's grouping is requested as a job, computed by the
worker, stored once, and read here. Every list is paged by a keyset in a total order, and every
read runs under ``PULSE_PROVENANCE_TIMEOUT_MS`` (this transaction only). Events are reached only
through the public service of Event Log Management; the engine never sees the database.
"""

import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Any

import structlog
from fastapi.concurrency import run_in_threadpool
from psycopg.errors import QueryCanceled
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.errors import PulseError
from pulse.leasing import JobQueue
from pulse.modules.event_logs import service as event_logs
from pulse.modules.variants.engine import ALGORITHM, ALGORITHM_VERSION, CONFIG, SCHEMA_VERSION
from pulse.modules.variants.identity import grouping_cache_key, grouping_id_for
from pulse.modules.variants.models import (
    Variant,
    VariantActivity,
    VariantCase,
    VariantGrouping,
    VariantJob,
    VariantKind,
    VariantStatus,
)

logger = structlog.get_logger("pulse.variants")

__all__ = [
    "CaseSelection",
    "DatasetTooLargeError",
    "GroupingDetail",
    "RankedVariant",
    "RankingPage",
    "Repeated",
    "StepRow",
    "VariantCaseRow",
    "VariantDetail",
    "VariantGroupingNotFoundError",
    "VariantJobNotFoundError",
    "VariantNotFoundError",
    "current",
    "get_grouping",
    "get_job",
    "get_variant",
    "grouping_id_of",
    "list_activities",
    "list_cases",
    "list_groupings",
    "ranking",
    "request_grouping",
    "variant_steps",
]

FIRST_STEPS = 30  # names that a reference to a variant carries; the rest is paged


class VariantJobNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Variant job not found"
    code = "variant-job-not-found"


class VariantGroupingNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Variant grouping not found"
    code = "variant-grouping-not-found"


class VariantNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Variant not found"
    code = "variant-not-found"


class DatasetTooLargeError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Dataset exceeds the variants limit"
    code = "dataset-too-large"


@asynccontextmanager
async def _bounded(session: AsyncSession, timeout_ms: int | None) -> AsyncIterator[None]:
    """Run reads under the provenance statement timeout (this transaction only), with the same
    problem as the event provenance queries. The API always passes the timeout; offline callers
    (the benchmark) may leave it out."""
    if timeout_ms is not None:
        await session.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))
    try:
        yield
    except DBAPIError as exc:
        if isinstance(exc.orig, QueryCanceled):
            raise event_logs.ProvenanceTimeoutError(
                f"The query was stopped after {timeout_ms} ms; try a smaller page."
            ) from exc
        raise


def grouping_id_of(job: VariantJob) -> uuid.UUID | None:
    """The stored outcome of a completed grouping job: the UUIDv5 of its cache key."""
    if job.kind is VariantKind.GROUPING and job.status is VariantStatus.COMPLETED:
        return grouping_id_for(job.cache_key)
    return None


def current(grouping: VariantGrouping) -> bool:
    """Whether the result comes from the version that this code computes."""
    return (
        grouping.algorithm == ALGORITHM
        and grouping.algorithm_version == ALGORITHM_VERSION
        and grouping.schema_version == SCHEMA_VERSION
    )


# --- requests ------------------------------------------------------------------------------


async def request_grouping(
    session: AsyncSession, settings: Settings, queue: JobQueue, dataset_id: uuid.UUID
) -> tuple[VariantJob, bool]:
    """The live job for this dataset, created if needed; (job, created).

    Identical concurrent requests share one job (a partial unique index on the cache key). A
    failed job does not block a new request.
    """
    identity = await event_logs.get_dataset_identity(session, dataset_id)
    if identity.event_count > settings.variants_max_events:
        raise DatasetTooLargeError(
            f"The dataset has {identity.event_count} events; the limit is "
            f"{settings.variants_max_events}."
        )
    fingerprint = identity.fingerprint()
    key = grouping_cache_key(fingerprint)
    for _ in range(3):  # a live job can fail between our insert and our read
        job_id = uuid.uuid4()
        inserted = await session.scalar(
            pg_insert(VariantJob)
            .values(
                id=job_id,
                dataset_id=dataset_id,
                kind=VariantKind.GROUPING,
                grouping_id=None,
                status=VariantStatus.PENDING,
                cache_key=key,
                dataset_fingerprint=fingerprint,
                algorithm=ALGORITHM,
                algorithm_version=ALGORITHM_VERSION,
                config=dict(CONFIG),
                attempts=0,
            )
            .on_conflict_do_nothing(
                index_elements=[VariantJob.cache_key], index_where=text("status <> 'failed'")
            )
            .returning(VariantJob.id)
        )
        await session.commit()
        if inserted is not None:
            try:
                await run_in_threadpool(queue.enqueue, job_id)
            except Exception:  # broker down: the reconciler hands the job over later
                logger.warning("variants.enqueue_deferred", job_id=str(job_id), exc_info=True)
            return await get_job(session, job_id), True
        existing = await session.scalar(
            select(VariantJob).where(
                VariantJob.cache_key == key, VariantJob.status != VariantStatus.FAILED
            )
        )
        if existing is not None:
            return existing, False
    msg = "could not settle on a variant job"
    raise RuntimeError(msg)


async def get_job(
    session: AsyncSession, job_id: uuid.UUID, timeout_ms: int | None = None
) -> VariantJob:
    async with _bounded(session, timeout_ms):
        job = await session.get(VariantJob, job_id, populate_existing=True)
    if job is None:
        raise VariantJobNotFoundError(f"No variant job with id {job_id}.")
    return job


# --- groupings -----------------------------------------------------------------------------


async def _grouping(session: AsyncSession, grouping_id: uuid.UUID) -> VariantGrouping:
    """The stored grouping, or 404. Call inside ``_bounded``."""
    grouping = await session.get(VariantGrouping, grouping_id)
    if grouping is None:
        raise VariantGroupingNotFoundError(f"No variant grouping with id {grouping_id}.")
    return grouping


async def list_groupings(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[Sequence[VariantGrouping], tuple[datetime, uuid.UUID] | None]:
    """A dataset's groupings, newest first, then by ID: a total order."""
    query = select(VariantGrouping).where(VariantGrouping.dataset_id == dataset_id)
    if after is not None:
        created, last = after
        query = query.where(
            (VariantGrouping.created_at < created)
            | ((VariantGrouping.created_at == created) & (VariantGrouping.id > last))
        )
    async with _bounded(session, timeout_ms):
        await event_logs.get_dataset(session, dataset_id)
        rows = (
            await session.scalars(
                query.order_by(VariantGrouping.created_at.desc(), VariantGrouping.id).limit(
                    limit + 1
                )
            )
        ).all()
    page = rows[:limit]
    if len(rows) > limit and page:
        return page, (page[-1].created_at, page[-1].id)
    return page, None


@dataclass(frozen=True)
class GroupingDetail:
    grouping: VariantGrouping
    activities_never_completed: int


async def get_grouping(
    session: AsyncSession, grouping_id: uuid.UUID, timeout_ms: int | None
) -> GroupingDetail:
    async with _bounded(session, timeout_ms):
        grouping = await _grouping(session, grouping_id)
        never = await session.scalar(
            select(func.count())
            .select_from(VariantActivity)
            .where(VariantActivity.grouping_id == grouping_id, VariantActivity.steps == 0)
        )
    return GroupingDetail(grouping, int(never or 0))


async def list_activities(
    session: AsyncSession,
    grouping_id: uuid.UUID,
    *,
    after: int | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[Sequence[VariantActivity], int | None]:
    """Every activity of the log by number (UTF-8 byte order), with its steps and other events."""
    async with _bounded(session, timeout_ms):
        await _grouping(session, grouping_id)
        query = select(VariantActivity).where(VariantActivity.grouping_id == grouping_id)
        if after is not None:
            query = query.where(VariantActivity.number > after)
        ordered = query.order_by(VariantActivity.number).limit(limit + 1)
        rows = (await session.scalars(ordered)).all()
    page = rows[:limit]
    return page, (page[-1].number if len(rows) > limit and page else None)


# --- the ranking and one variant -----------------------------------------------------------


@dataclass(frozen=True)
class RankedVariant:
    number: int
    position: int
    rank: int
    tied: bool
    cases: int
    order_dependent_cases: int
    step_count: int
    first_steps: list[str]  # up to FIRST_STEPS names: ``step_count`` says how many there are


@dataclass(frozen=True)
class RankingPage:
    grouping: VariantGrouping
    variants_for_80_percent: int
    items: list[RankedVariant]
    next_position: int | None


_RANKED_COLUMNS = (
    Variant.number,
    Variant.position,
    Variant.rank,
    Variant.tied,
    Variant.cases,
    Variant.order_dependent_cases,
    Variant.step_count,
    Variant.steps[1:FIRST_STEPS].label("first_steps"),
)

# The fewest variants, from the top of the ranking, that hold at least 80% of the selected cases:
# whole numbers only, so that no rounded share decides it. ``position`` has no gaps, so the
# position of the last variant that is needed is also how many are needed.
_COVER = text(
    """
    SELECT min(position) FROM (
        SELECT position, sum(cases) OVER (ORDER BY position) AS covered
        FROM variant WHERE grouping_id = :grouping_id
    ) AS running
    WHERE covered * 100 >= CAST(:selected AS bigint) * 80
    """
)

_REPEATED = text(
    """
    SELECT a.activity AS activity, count(*) AS times
    FROM variant AS v
    CROSS JOIN LATERAL unnest(v.steps) AS s(n)
    JOIN variant_activity AS a ON a.grouping_id = v.grouping_id AND a.number = s.n
    WHERE v.grouping_id = :grouping_id AND v.number = :number
    GROUP BY a.number, a.activity
    HAVING count(*) > 1
    ORDER BY a.number
    """
)


async def _names(
    session: AsyncSession, grouping_id: uuid.UUID, numbers: set[int]
) -> dict[int, str]:
    """The activity names behind some numbers of one grouping."""
    if not numbers:
        return {}
    rows = await session.execute(
        select(VariantActivity.number, VariantActivity.activity).where(
            VariantActivity.grouping_id == grouping_id,
            VariantActivity.number.in_(sorted(numbers)),
        )
    )
    return {number: activity for number, activity in rows.all()}


def _ranked(row: Any, names: dict[int, str]) -> RankedVariant:
    return RankedVariant(
        number=row.number,
        position=row.position,
        rank=row.rank,
        tied=row.tied,
        cases=row.cases,
        order_dependent_cases=row.order_dependent_cases,
        step_count=row.step_count,
        first_steps=[names[step] for step in row.first_steps],
    )


async def ranking(
    session: AsyncSession,
    grouping_id: uuid.UUID,
    *,
    after: int | None,
    limit: int,
    timeout_ms: int | None,
) -> RankingPage:
    """Variants by position: most cases first, then their sequences (ADR-0039).

    A filter does not exist yet (ADR-0041, T10): the selection is every case with a step.
    """
    async with _bounded(session, timeout_ms):
        grouping = await _grouping(session, grouping_id)
        query = select(*_RANKED_COLUMNS).where(Variant.grouping_id == grouping_id)
        if after is not None:
            query = query.where(Variant.position > after)
        rows = (await session.execute(query.order_by(Variant.position).limit(limit + 1))).all()
        page = rows[:limit]
        names = await _names(
            session, grouping_id, {step for row in page for step in row.first_steps}
        )
        covering = 0
        if grouping.cases_with_steps > 0:
            covering = (
                await session.scalar(
                    _COVER, {"grouping_id": grouping_id, "selected": grouping.cases_with_steps}
                )
                or 0
            )
    items = [_ranked(row, names) for row in page]
    return RankingPage(
        grouping=grouping,
        variants_for_80_percent=int(covering),
        items=items,
        next_position=page[-1].position if len(rows) > limit and page else None,
    )


@dataclass(frozen=True)
class Repeated:
    activity: str
    times: int


@dataclass(frozen=True)
class VariantDetail:
    variant: RankedVariant
    repeated: list[Repeated]
    cases_with_steps: int  # the denominator of a share of this variant


async def _variant_row(session: AsyncSession, grouping_id: uuid.UUID, number: int) -> Any:
    row = (
        await session.execute(
            select(*_RANKED_COLUMNS).where(
                Variant.grouping_id == grouping_id, Variant.number == number
            )
        )
    ).one_or_none()
    if row is None:
        raise VariantNotFoundError(f"Grouping {grouping_id} has no variant {number}.")
    return row


async def get_variant(
    session: AsyncSession, grouping_id: uuid.UUID, number: int, timeout_ms: int | None
) -> VariantDetail:
    async with _bounded(session, timeout_ms):
        grouping = await _grouping(session, grouping_id)
        row = await _variant_row(session, grouping_id, number)
        names = await _names(session, grouping_id, set(row.first_steps))
        repeated = (
            await session.execute(_REPEATED, {"grouping_id": grouping_id, "number": number})
        ).all()
    return VariantDetail(
        variant=_ranked(row, names),
        repeated=[Repeated(activity=found.activity, times=int(found.times)) for found in repeated],
        cases_with_steps=grouping.cases_with_steps,
    )


@dataclass(frozen=True)
class StepRow:
    number: int  # the place in the sequence, from 1
    activity: str


async def variant_steps(
    session: AsyncSession,
    grouping_id: uuid.UUID,
    number: int,
    *,
    after: int,
    limit: int,
    timeout_ms: int | None,
) -> tuple[list[StepRow], int | None]:
    """A variant's steps in order, from the place after ``after`` (0 for the first page)."""
    async with _bounded(session, timeout_ms):
        await _grouping(session, grouping_id)
        step_count = await session.scalar(
            select(Variant.step_count).where(
                Variant.grouping_id == grouping_id, Variant.number == number
            )
        )
        if step_count is None:
            raise VariantNotFoundError(f"Grouping {grouping_id} has no variant {number}.")
        if after >= step_count:  # also keeps the slice inside what an array index can hold
            return [], None
        activities = await session.scalar(
            select(Variant.steps[after + 1 : min(after + limit, step_count)]).where(
                Variant.grouping_id == grouping_id, Variant.number == number
            )
        )
        names = await _names(session, grouping_id, set(activities or []))
    activities = activities or []
    page = [
        StepRow(number=after + offset, activity=names[activity])
        for offset, activity in enumerate(activities, start=1)
    ]
    return page, (page[-1].number if page and page[-1].number < step_count else None)


# --- cases ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class VariantCaseRow:
    case_id: str
    variant_number: int | None
    started_us: int
    ended_us: int
    other_events: int
    order_dependent: bool


@dataclass(frozen=True)
class CaseSelection:
    """Which cases of a grouping to list. Every member that is set has to hold: *and*.

    Each is the list behind a number of the grouping: a variant's cases, its order-dependent
    cases, the cases without a step, the cases with other events. ``False`` selects the others.
    """

    variant: int | None = None
    order_dependent: bool | None = None
    without_steps: bool | None = None
    with_other_events: bool | None = None


async def list_cases(
    session: AsyncSession,
    grouping_id: uuid.UUID,
    selection: CaseSelection,
    *,
    after: str | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[list[VariantCaseRow], str | None]:
    """Cases by case ID (UTF-8 byte order), in a total order: the case ID is the key."""
    variant, order_dependent = selection.variant, selection.order_dependent
    without_steps, with_other_events = selection.without_steps, selection.with_other_events
    async with _bounded(session, timeout_ms):
        await _grouping(session, grouping_id)
        if variant is not None:
            await _variant_row(session, grouping_id, variant)
        query = select(
            VariantCase.case_id,
            VariantCase.variant_number,
            VariantCase.started_us,
            VariantCase.ended_us,
            VariantCase.other_events,
            VariantCase.instants.is_not(None).label("order_dependent"),
        ).where(VariantCase.grouping_id == grouping_id)
        if variant is not None:
            query = query.where(VariantCase.variant_number == variant)
        if order_dependent is not None:
            query = query.where(
                VariantCase.instants.is_not(None)
                if order_dependent
                else VariantCase.instants.is_(None)
            )
        if without_steps is not None:
            query = query.where(
                VariantCase.variant_number.is_(None)
                if without_steps
                else VariantCase.variant_number.is_not(None)
            )
        if with_other_events is not None:
            query = query.where(
                VariantCase.other_events > 0 if with_other_events else VariantCase.other_events == 0
            )
        if after is not None:
            query = query.where(VariantCase.case_id > after)
        rows = (await session.execute(query.order_by(VariantCase.case_id).limit(limit + 1))).all()
    page = [
        VariantCaseRow(
            case_id=row.case_id,
            variant_number=row.variant_number,
            started_us=row.started_us,
            ended_us=row.ended_us,
            other_events=row.other_events,
            order_dependent=row.order_dependent,
        )
        for row in rows[:limit]
    ]
    return page, (page[-1].case_id if len(rows) > limit and page else None)
