"""Public interface of the variant explorer (ADR-0039, ADR-0040, ADR-0041).

Requests and reads for the HTTP API: a dataset's grouping, a comparison of two filters over it
and its clusters of near-identical variants are requested as jobs, computed by the worker, stored
once, and read here. A filtered ranking and every case list behind a filter are derived per
request, from the one outcome expression of ``filters``. So are the variants that a clustering
left out, and the difference of two variants, which is computed in a worker thread. Every list
is paged by a keyset in a total order, and every read runs under ``PULSE_PROVENANCE_TIMEOUT_MS``
(this transaction only). Events are reached only through the public service of Event Log
Management; the engine never sees the database.
"""

import uuid
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Any

import structlog
from fastapi.concurrency import run_in_threadpool
from psycopg.errors import QueryCanceled
from sqlalchemy import ColumnElement, Select, and_, false, func, or_, select, text, true
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from pulse.config import Settings
from pulse.errors import PulseError
from pulse.leasing import JobQueue
from pulse.modules.event_logs import service as event_logs
from pulse.modules.variants import filters
from pulse.modules.variants.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    CONFIG,
    SCHEMA_VERSION,
    clustering,
    comparison,
)
from pulse.modules.variants.engine.clustering import Part
from pulse.modules.variants.engine.comparison import (
    BORDERLINE,
    OUT,
    SELECTED,
    WITHOUT_STEPS,
    SideTotals,
)
from pulse.modules.variants.engine.distance import Change, difference
from pulse.modules.variants.engine.filters import CaseFilter, InvalidCaseFilterError
from pulse.modules.variants.identity import (
    CLUSTERING_GROUPING_VERSIONS,
    clustering_cache_key,
    clustering_id_for,
    comparison_cache_key,
    comparison_id_for,
    grouping_cache_key,
    grouping_id_for,
)
from pulse.modules.variants.models import (
    Variant,
    VariantActivity,
    VariantCase,
    VariantClustering,
    VariantClusterMember,
    VariantComparison,
    VariantComparisonItem,
    VariantGrouping,
    VariantJob,
    VariantKind,
    VariantStatus,
)

logger = structlog.get_logger("pulse.variants")

__all__ = [
    "CaseSelection",
    "ClusterMemberRow",
    "ClusterPage",
    "ClusterRow",
    "ComparisonCaseSelection",
    "ComparisonDetail",
    "ComparisonItemRow",
    "DatasetTooLargeError",
    "DifferenceTooLongError",
    "GroupingDetail",
    "GroupingNotSupportedError",
    "InvalidFilterError",
    "LargestShare",
    "RankedVariant",
    "RankingItem",
    "RankingPage",
    "Repeated",
    "StepRow",
    "UnknownActivityError",
    "VariantCaseRow",
    "VariantClusteringNotFoundError",
    "VariantComparisonNotFoundError",
    "VariantDetail",
    "VariantDifference",
    "VariantGroupingNotFoundError",
    "VariantJobNotFoundError",
    "VariantNotFoundError",
    "current",
    "current_clustering",
    "current_comparison",
    "get_clustering",
    "get_comparison",
    "get_grouping",
    "get_job",
    "get_variant",
    "list_activities",
    "list_cases",
    "list_cluster_members",
    "list_clusterings",
    "list_clusters",
    "list_comparison_cases",
    "list_comparison_items",
    "list_comparisons",
    "list_groupings",
    "list_left_out",
    "outcome_id_of",
    "parse_filter",
    "ranking",
    "request_clustering",
    "request_comparison",
    "request_grouping",
    "variant_difference",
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


class VariantComparisonNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Variant comparison not found"
    code = "variant-comparison-not-found"


class VariantClusteringNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Variant clustering not found"
    code = "variant-clustering-not-found"


class DifferenceTooLongError(PulseError):
    """The detail holds the limit, never a name."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Variant too long to compare step by step"
    code = "difference-too-long"


class InvalidFilterError(PulseError):
    """The detail says which rule was broken, never what was submitted."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Invalid case filter"
    code = "invalid-case-filter"


class UnknownActivityError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Activity not in the grouping"
    code = "unknown-activity"


class GroupingNotSupportedError(PulseError):
    status = HTTPStatus.CONFLICT
    title = "Grouping version not supported"
    code = "grouping-not-supported"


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


def outcome_id_of(job: VariantJob) -> uuid.UUID | None:
    """The stored outcome of a completed job: the UUIDv5 of its cache key, in the namespace of
    its kind."""
    if job.status is not VariantStatus.COMPLETED:
        return None
    if job.kind is VariantKind.GROUPING:
        return grouping_id_for(job.cache_key)
    if job.kind is VariantKind.COMPARISON:
        return comparison_id_for(job.cache_key)
    return clustering_id_for(job.cache_key)


def current_clustering(found: VariantClustering) -> bool:
    """Whether the clustering comes from the version that this code computes."""
    return (
        found.algorithm == clustering.ALGORITHM
        and found.algorithm_version == clustering.ALGORITHM_VERSION
        and found.schema_version == clustering.SCHEMA_VERSION
    )


def current_comparison(found: VariantComparison) -> bool:
    """Whether the comparison comes from the version that this code computes."""
    return (
        found.algorithm == comparison.ALGORITHM
        and found.algorithm_version == comparison.ALGORITHM_VERSION
        and found.schema_version == comparison.SCHEMA_VERSION
    )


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
    return await _submit(
        session,
        queue,
        key,
        {
            "dataset_id": dataset_id,
            "kind": VariantKind.GROUPING,
            "grouping_id": None,
            "dataset_fingerprint": fingerprint,
            "algorithm": ALGORITHM,
            "algorithm_version": ALGORITHM_VERSION,
            "config": dict(CONFIG),
        },
    )


async def request_comparison(
    session: AsyncSession,
    settings: Settings,
    queue: JobQueue,
    grouping_id: uuid.UUID,
    filter_a: CaseFilter,
    filter_b: CaseFilter,
) -> tuple[VariantJob, bool]:
    """The live job for this comparison, created if needed; (job, created).

    Two spellings of one filter have one canonical form, so they share the job and the result.
    """
    async with _bounded(session, settings.provenance_timeout_ms):
        grouping = await _grouping(session, grouping_id)
        if grouping.algorithm != ALGORITHM or (
            grouping.algorithm_version not in comparison.GROUPING_VERSIONS
        ):
            raise GroupingNotSupportedError(
                "This code does not read a grouping of this version; request the grouping again."
            )
        await _resolved(session, grouping_id, filter_a, filter_b)
    max_steps = settings.variants_comparison_max_steps
    key = comparison_cache_key(grouping.id, grouping.checksum, filter_a, filter_b, max_steps)
    values = {
        "dataset_id": grouping.dataset_id,
        "kind": VariantKind.COMPARISON,
        "grouping_id": grouping.id,
        "dataset_fingerprint": grouping.dataset_fingerprint,
        "algorithm": comparison.ALGORITHM,
        "algorithm_version": comparison.ALGORITHM_VERSION,
        "config": {"a": filter_a.canonical(), "b": filter_b.canonical(), "max_steps": max_steps},
    }
    await session.commit()  # the statement timeout of the reads ends with their transaction
    return await _submit(session, queue, key, values)


async def _submit(
    session: AsyncSession, queue: JobQueue, key: str, values: Mapping[str, Any]
) -> tuple[VariantJob, bool]:
    """Insert a pending job unless a live one has this key, and hand it over; (job, created)."""
    for _ in range(3):  # a live job can fail between our insert and our read
        job_id = uuid.uuid4()
        inserted = await session.scalar(
            pg_insert(VariantJob)
            .values(
                **values,
                id=job_id,
                status=VariantStatus.PENDING,
                cache_key=key,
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
class RankingItem:
    """One row of a ranking. ``variant`` has the places of the whole grouping; the other members
    are of the selection."""

    variant: RankedVariant
    position: int
    rank: int
    tied: bool
    cases: int
    order_dependent_cases: int


@dataclass(frozen=True)
class RankingPage:
    grouping: VariantGrouping
    filter: CaseFilter | None  # None: every case
    totals: SideTotals
    variants: int  # variants with a selected case
    variants_for_80_percent: int
    items: list[RankingItem]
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
    return {row.number: row.activity for row in rows.all()}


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


async def _refs(
    session: AsyncSession, grouping_id: uuid.UUID, numbers: set[int]
) -> dict[int, RankedVariant]:
    """The variants with these numbers, each with its place in the whole grouping."""
    if not numbers:
        return {}
    rows = (
        await session.execute(
            select(*_RANKED_COLUMNS).where(
                Variant.grouping_id == grouping_id, Variant.number.in_(sorted(numbers))
            )
        )
    ).all()
    names = await _names(session, grouping_id, {step for row in rows for step in row.first_steps})
    return {row.number: _ranked(row, names) for row in rows}


async def ranking(
    session: AsyncSession,
    grouping_id: uuid.UUID,
    *,
    after: int | None,
    limit: int,
    timeout_ms: int | None,
    case_filter: CaseFilter | None = None,
) -> RankingPage:
    """Variants by position: most cases first, then their sequences (ADR-0039).

    Without a filter the selection is every case with a step, and the stored places are read.
    With one, the selected cases are grouped and ranked here, per request (ADR-0041).
    """
    async with _bounded(session, timeout_ms):
        grouping = await _grouping(session, grouping_id)
        if case_filter is not None:
            (resolved,) = await _resolved(session, grouping_id, case_filter)
            return await _filtered_ranking(
                session, grouping, case_filter, resolved, after=after or 0, limit=limit
            )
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
    items = [
        RankingItem(
            variant=found,
            position=found.position,
            rank=found.rank,
            tied=found.tied,
            cases=found.cases,
            order_dependent_cases=found.order_dependent_cases,
        )
        for found in (_ranked(row, names) for row in page)
    ]
    return RankingPage(
        grouping=grouping,
        filter=None,
        totals=SideTotals(
            selected=grouping.cases_with_steps,
            borderline=0,
            without_steps=grouping.cases - grouping.cases_with_steps,
            out=0,
            order_dependent=grouping.order_dependent_cases,
        ),
        variants=grouping.variants,
        variants_for_80_percent=int(covering),
        items=items,
        next_position=page[-1].position if len(rows) > limit and page else None,
    )


def _filtered_statement(
    grouping_id: uuid.UUID, resolved: filters.ResolvedFilter, *, after: int, limit: int
) -> Select[*tuple[Any, ...]]:
    """One statement for a filtered page, so that the outcomes are computed once: every row
    carries the totals, and the rows of the page carry a variant."""
    outcomes = (
        filters.with_variant(
            select(
                VariantCase.variant_number.label("number"),
                VariantCase.instants.is_not(None).label("dependent"),
                filters.outcome_expression(resolved).label("outcome"),
            )
        )
        .where(VariantCase.grouping_id == grouping_id)
        .cte("outcomes")
    )
    outcome = outcomes.c.outcome
    totals = select(
        func.count().filter(outcome == SELECTED).label("selected"),
        func.count().filter(outcome == BORDERLINE).label("borderline"),
        func.count().filter(outcome == WITHOUT_STEPS).label("without_steps"),
        func.count().filter(outcome == OUT).label("out"),
        func.count().filter(and_(outcome == SELECTED, outcomes.c.dependent)).label("dependent"),
    ).cte("totals")
    counted = (
        select(
            outcomes.c.number,
            func.count().label("cases"),
            func.count().filter(outcomes.c.dependent).label("order_dependent_cases"),
        )
        .where(outcome == SELECTED)
        .group_by(outcomes.c.number)
        .cte("counted")
    )
    # Most cases first, then by number: the order of the sequences (ADR-0039).
    order = (counted.c.cases.desc(), counted.c.number)
    ranked = select(
        counted.c.number,
        counted.c.cases,
        counted.c.order_dependent_cases,
        func.row_number().over(order_by=order).label("position"),
        func.rank().over(order_by=counted.c.cases.desc()).label("rank"),
        (func.count().over(partition_by=counted.c.cases) > 1).label("tied"),
        func.sum(counted.c.cases).over(order_by=order).label("covered"),
    ).cte("ranked")
    selected = select(totals.c.selected).scalar_subquery()
    # The 80 percent in whole numbers, as for the whole grouping.
    covering = select(
        func.count().label("variants"),
        func.min(ranked.c.position).filter(ranked.c.covered * 100 >= selected * 80).label("needed"),
    ).cte("covering")
    page = (
        select(ranked)
        .where(ranked.c.position > after)
        .order_by(ranked.c.position)
        .limit(limit + 1)
        .cte("page")
    )
    return (
        select(
            totals,
            covering,
            page.c.number,
            page.c.position,
            page.c.rank,
            page.c.tied,
            page.c.cases,
            page.c.order_dependent_cases,
        )
        .select_from(totals.join(covering, true()).outerjoin(page, true()))
        .order_by(page.c.position)
    )


async def _filtered_ranking(
    session: AsyncSession,
    grouping: VariantGrouping,
    case_filter: CaseFilter,
    resolved: filters.ResolvedFilter,
    *,
    after: int,
    limit: int,
) -> RankingPage:
    """Call inside ``_bounded``."""
    statement = _filtered_statement(grouping.id, resolved, after=after, limit=limit)
    rows = (await session.execute(statement)).all()
    summary = rows[0]
    found = [row for row in rows if row.number is not None]
    page = found[:limit]
    refs = await _refs(session, grouping.id, {row.number for row in page})
    return RankingPage(
        grouping=grouping,
        filter=case_filter,
        totals=SideTotals(
            selected=summary.selected,
            borderline=summary.borderline,
            without_steps=summary.without_steps,
            out=summary.out,
            order_dependent=summary.dependent,
        ),
        variants=summary.variants,
        variants_for_80_percent=summary.needed or 0,
        items=[
            RankingItem(
                variant=refs[row.number],
                position=row.position,
                rank=row.rank,
                tied=row.tied,
                cases=row.cases,
                order_dependent_cases=row.order_dependent_cases,
            )
            for row in page
        ],
        next_position=page[-1].position if len(found) > limit and page else None,
    )


async def _resolved(
    session: AsyncSession, grouping_id: uuid.UUID, *given: CaseFilter
) -> list[filters.ResolvedFilter]:
    """The filters in the numbers of the grouping, or 422 with the number of unknown names."""
    found_names = await session.execute(filters.activity_query(grouping_id, *given))
    numbers = {row.activity: row.number for row in found_names}
    unknown = filters.unknown_names(numbers, *given)
    if unknown:
        raise UnknownActivityError(
            f"{unknown} of the activity names given are not activities with a step in this "
            "grouping."
        )
    return [filters.resolve(found, numbers) for found in given]


def parse_filter(given: Mapping[str, Any]) -> CaseFilter:
    """A requested filter in its normalised form, or 422 naming the rule that it breaks."""
    try:
        return CaseFilter.parse(given)
    except InvalidCaseFilterError as exc:
        raise InvalidFilterError(f"{str(exc).capitalize()}.") from exc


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
    outcome: str | None = None  # of the filter, when one was given


@dataclass(frozen=True)
class CaseSelection:
    """Which cases of a grouping to list. Every member that is set has to hold: *and*.

    Each is the list behind a number of the grouping: a variant's cases, its order-dependent
    cases, the cases without a step, the cases with other events. ``False`` selects the others.
    With a filter, each case has its outcome, and ``outcome`` lists the cases of one.
    """

    variant: int | None = None
    order_dependent: bool | None = None
    without_steps: bool | None = None
    with_other_events: bool | None = None
    filter: CaseFilter | None = None
    outcome: str | None = None


_CASE_COLUMNS = (
    VariantCase.case_id,
    VariantCase.variant_number,
    VariantCase.started_us,
    VariantCase.ended_us,
    VariantCase.other_events,
    VariantCase.instants.is_not(None).label("order_dependent"),
)


def _by_dependence(
    query: Select[*tuple[Any, ...]], order_dependent: bool | None
) -> Select[*tuple[Any, ...]]:
    if order_dependent is None:
        return query
    return query.where(
        VariantCase.instants.is_not(None) if order_dependent else VariantCase.instants.is_(None)
    )


async def _case_page(
    session: AsyncSession, query: Select[*tuple[Any, ...]], *, after: str | None, limit: int
) -> tuple[list[VariantCaseRow], str | None]:
    """One page of cases by case ID. Call inside ``_bounded``."""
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
            outcome=row._mapping.get("outcome"),
        )
        for row in rows[:limit]
    ]
    return page, (page[-1].case_id if len(rows) > limit and page else None)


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
    variant = selection.variant
    without_steps, with_other_events = selection.without_steps, selection.with_other_events
    async with _bounded(session, timeout_ms):
        await _grouping(session, grouping_id)
        if variant is not None:
            await _variant_row(session, grouping_id, variant)
        query: Select[*tuple[Any, ...]] = select(*_CASE_COLUMNS)
        if selection.filter is not None:
            (resolved,) = await _resolved(session, grouping_id, selection.filter)
            expression = filters.outcome_expression(resolved)
            query = filters.with_variant(query.add_columns(expression.label("outcome")))
            if selection.outcome is not None:
                query = query.where(expression == selection.outcome)
        query = query.where(VariantCase.grouping_id == grouping_id)
        if variant is not None:
            query = query.where(VariantCase.variant_number == variant)
        query = _by_dependence(query, selection.order_dependent)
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
        return await _case_page(session, query, after=after, limit=limit)


# --- comparisons ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LargestShare:
    """The two whole numbers of the largest share on any row: a variant's cases of one side over
    that side's selected cases."""

    cases: int
    selected: int


@dataclass(frozen=True)
class ComparisonDetail:
    comparison: VariantComparison
    largest_share: LargestShare | None  # None: no row


@dataclass(frozen=True)
class ComparisonItemRow:
    item: VariantComparisonItem
    variant: RankedVariant
    could_be: RankedVariant | None


@dataclass(frozen=True)
class ComparisonCaseSelection:
    """``side`` is ``a``, ``b``, ``both``, ``neither``, or an outcome and a side, such as
    ``borderline_a``. The other members narrow it: *and*."""

    side: str
    variant: int | None = None
    order_dependent: bool | None = None


async def _comparison(session: AsyncSession, comparison_id: uuid.UUID) -> VariantComparison:
    """The stored comparison, or 404. Call inside ``_bounded``."""
    found = await session.get(VariantComparison, comparison_id)
    if found is None:
        raise VariantComparisonNotFoundError(f"No variant comparison with id {comparison_id}.")
    return found


async def list_comparisons(
    session: AsyncSession,
    grouping_id: uuid.UUID,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[Sequence[VariantComparison], tuple[datetime, uuid.UUID] | None]:
    """A grouping's comparisons, newest first, then by ID: a total order."""
    query = select(VariantComparison).where(VariantComparison.grouping_id == grouping_id)
    if after is not None:
        created, last = after
        query = query.where(
            (VariantComparison.created_at < created)
            | ((VariantComparison.created_at == created) & (VariantComparison.id > last))
        )
    async with _bounded(session, timeout_ms):
        await _grouping(session, grouping_id)
        rows = (
            await session.scalars(
                query.order_by(VariantComparison.created_at.desc(), VariantComparison.id).limit(
                    limit + 1
                )
            )
        ).all()
    page = rows[:limit]
    if len(rows) > limit and page:
        return page, (page[-1].created_at, page[-1].id)
    return page, None


async def _largest_share(session: AsyncSession, found: VariantComparison) -> LargestShare | None:
    """Shares are compared as whole-number products. Among equal shares it is the first row in
    display order, and in that row side A."""
    item = VariantComparisonItem
    mine = item.comparison_id == found.id
    largest = select(
        func.coalesce(func.max(item.a_cases), -1), func.coalesce(func.max(item.b_cases), -1)
    ).where(mine)
    most_a, most_b = (await session.execute(largest)).one()
    if most_a < 0:  # no row at all
        return None
    a, b = found.totals["a"]["selected"], found.totals["b"]["selected"]
    # A side without a selected case has no shares.
    difference = most_a * b - most_b * a if a and b else (1 if a else -1)
    if difference == 0:
        first = (
            await session.execute(
                select(item.a_cases)
                .where(mine, or_(item.a_cases == most_a, item.b_cases == most_b))
                .order_by(item.place)
                .limit(1)
            )
        ).scalar_one()
        difference = 1 if first == most_a else -1
    return LargestShare(most_a, a) if difference > 0 else LargestShare(most_b, b)


async def get_comparison(
    session: AsyncSession, comparison_id: uuid.UUID, timeout_ms: int | None
) -> ComparisonDetail:
    async with _bounded(session, timeout_ms):
        found = await _comparison(session, comparison_id)
        largest = await _largest_share(session, found)
    return ComparisonDetail(found, largest)


async def list_comparison_items(
    session: AsyncSession,
    comparison_id: uuid.UUID,
    *,
    change: str | None,
    unsure: bool | None,
    after: int | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[list[ComparisonItemRow], int | None]:
    """The variants of a comparison by place: the display order of ADR-0041."""
    item = VariantComparisonItem
    async with _bounded(session, timeout_ms):
        found = await _comparison(session, comparison_id)
        query = select(item).where(item.comparison_id == comparison_id)
        if change is not None:
            query = query.where(item.change == change)
        if unsure is not None:
            query = query.where(item.unsure.is_(unsure))
        if after is not None:
            query = query.where(item.place > after)
        rows = (await session.scalars(query.order_by(item.place).limit(limit + 1))).all()
        page = rows[:limit]
        numbers = {row.variant_number for row in page}
        numbers |= {row.could_be for row in page if row.could_be is not None}
        refs = await _refs(session, found.grouping_id, numbers)
    items = [
        ComparisonItemRow(
            item=row,
            variant=refs[row.variant_number],
            could_be=None if row.could_be is None else refs[row.could_be],
        )
        for row in page
    ]
    return items, (page[-1].place if len(rows) > limit and page else None)


def _side_condition(side: str, a: ColumnElement[str], b: ColumnElement[str]) -> ColumnElement[bool]:
    if side == "a":
        return a == SELECTED
    if side == "b":
        return b == SELECTED
    if side == "both":
        return and_(a == SELECTED, b == SELECTED)
    if side == "neither":
        return and_(a != SELECTED, b != SELECTED)
    outcome, _, which = side.rpartition("_")
    return (a if which == "a" else b) == outcome


async def list_comparison_cases(
    session: AsyncSession,
    comparison_id: uuid.UUID,
    selection: ComparisonCaseSelection,
    *,
    after: str | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[list[VariantCaseRow], str | None]:
    """The cases behind a number of a comparison, by case ID.

    They are computed from the stored filters, by the code of their stored version.
    """
    async with _bounded(session, timeout_ms):
        found = await _comparison(session, comparison_id)
        grouping_id = found.grouping_id
        if selection.variant is not None:
            await _variant_row(session, grouping_id, selection.variant)
        stored = [CaseFilter.from_canonical(found.filter_a)]
        stored.append(CaseFilter.from_canonical(found.filter_b))
        a, b = (
            filters.outcome_expression(resolved)
            for resolved in await _resolved(session, grouping_id, *stored)
        )
        query = filters.with_variant(select(*_CASE_COLUMNS)).where(
            VariantCase.grouping_id == grouping_id, _side_condition(selection.side, a, b)
        )
        if selection.variant is not None:
            query = query.where(VariantCase.variant_number == selection.variant)
        query = _by_dependence(query, selection.order_dependent)
        return await _case_page(session, query, after=after, limit=limit)


# --- clusters and differences (ADR-0042) ----------------------------------------------------


async def request_clustering(
    session: AsyncSession, settings: Settings, queue: JobQueue, grouping_id: uuid.UUID
) -> tuple[VariantJob, bool]:
    """The live job for this grouping and the budgets of the settings; (job, created).

    Another budget is another key: a new clustering beside the earlier one, which stays.
    """
    async with _bounded(session, settings.provenance_timeout_ms):
        grouping = await _grouping(session, grouping_id)
        if grouping.algorithm != ALGORITHM or (
            grouping.algorithm_version not in CLUSTERING_GROUPING_VERSIONS
        ):
            raise GroupingNotSupportedError(
                "This code does not read a grouping of this version; request the grouping again."
            )
    budgets = {
        "max_variants": settings.variants_cluster_max_variants,
        "max_steps": settings.variants_cluster_max_steps,
    }
    key = clustering_cache_key(grouping.id, grouping.checksum, **budgets)
    values = {
        "dataset_id": grouping.dataset_id,
        "kind": VariantKind.CLUSTERING,
        "grouping_id": grouping.id,
        "dataset_fingerprint": grouping.dataset_fingerprint,
        "algorithm": clustering.ALGORITHM,
        "algorithm_version": clustering.ALGORITHM_VERSION,
        "config": budgets,
    }
    await session.commit()  # the statement timeout of the reads ends with their transaction
    return await _submit(session, queue, key, values)


async def _clustering(session: AsyncSession, clustering_id: uuid.UUID) -> VariantClustering:
    """The stored clustering, or 404. Call inside ``_bounded``."""
    found = await session.get(VariantClustering, clustering_id)
    if found is None:
        raise VariantClusteringNotFoundError(f"No variant clustering with id {clustering_id}.")
    return found


async def list_clusterings(
    session: AsyncSession,
    grouping_id: uuid.UUID,
    *,
    after: tuple[datetime, uuid.UUID] | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[Sequence[VariantClustering], tuple[datetime, uuid.UUID] | None]:
    """A grouping's clusterings, newest first, then by ID: a total order."""
    query = select(VariantClustering).where(VariantClustering.grouping_id == grouping_id)
    if after is not None:
        created, last = after
        query = query.where(
            (VariantClustering.created_at < created)
            | ((VariantClustering.created_at == created) & (VariantClustering.id > last))
        )
    async with _bounded(session, timeout_ms):
        await _grouping(session, grouping_id)
        rows = (
            await session.scalars(
                query.order_by(VariantClustering.created_at.desc(), VariantClustering.id).limit(
                    limit + 1
                )
            )
        ).all()
    page = rows[:limit]
    if len(rows) > limit and page:
        return page, (page[-1].created_at, page[-1].id)
    return page, None


async def get_clustering(
    session: AsyncSession, clustering_id: uuid.UUID, timeout_ms: int | None
) -> VariantClustering:
    async with _bounded(session, timeout_ms):
        return await _clustering(session, clustering_id)


@dataclass(frozen=True)
class ClusterRow:
    representative: RankedVariant
    variants: int  # the representative and its members
    cases: int


@dataclass(frozen=True)
class ClusterPage:
    clusters: int  # all of this threshold, not only of this page
    items: list[ClusterRow]
    next_position: int | None


async def list_clusters(
    session: AsyncSession,
    clustering_id: uuid.UUID,
    max_edits: int,
    *,
    after: int | None,
    limit: int,
    timeout_ms: int | None,
) -> ClusterPage:
    """The clusters of one threshold, by the ranking position of their representatives."""
    member = VariantClusterMember
    mine = and_(member.clustering_id == clustering_id, member.max_edits == max_edits)
    async with _bounded(session, timeout_ms):
        found = await _clustering(session, clustering_id)
        total = await session.scalar(
            select(func.count())
            .select_from(member)
            .where(mine, member.variant_number == member.representative)
        )
        joined, head = aliased(Variant), aliased(Variant)
        query = (
            select(
                member.representative,
                head.position,
                func.count().label("variants"),
                func.sum(joined.cases).label("cases"),
            )
            .join(
                joined,
                and_(
                    joined.grouping_id == found.grouping_id, joined.number == member.variant_number
                ),
            )
            .join(
                head,
                and_(head.grouping_id == found.grouping_id, head.number == member.representative),
            )
            .where(mine)
            .group_by(member.representative, head.position)
        )
        if after is not None:
            query = query.where(head.position > after)
        rows = (await session.execute(query.order_by(head.position).limit(limit + 1))).all()
        page = rows[:limit]
        refs = await _refs(session, found.grouping_id, {row.representative for row in page})
    return ClusterPage(
        clusters=int(total or 0),
        items=[
            ClusterRow(refs[row.representative], int(row.variants), int(row.cases)) for row in page
        ],
        next_position=page[-1].position if len(rows) > limit and page else None,
    )


@dataclass(frozen=True)
class ClusterMemberRow:
    variant: RankedVariant
    representative: int
    distance: int


async def list_cluster_members(
    session: AsyncSession,
    clustering_id: uuid.UUID,
    max_edits: int,
    representative: int,
    *,
    after: tuple[int, int] | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[list[ClusterMemberRow], tuple[int, int] | None]:
    """A cluster's variants, its representative first: by distance, then ranking position.

    A variant that represents no cluster at this threshold has an empty list.
    """
    member = VariantClusterMember
    async with _bounded(session, timeout_ms):
        found = await _clustering(session, clustering_id)
        await _variant_row(session, found.grouping_id, representative)
        query = (
            select(member.variant_number, member.distance, Variant.position)
            .join(
                Variant,
                and_(
                    Variant.grouping_id == found.grouping_id,
                    Variant.number == member.variant_number,
                ),
            )
            .where(
                member.clustering_id == clustering_id,
                member.max_edits == max_edits,
                member.representative == representative,
            )
        )
        if after is not None:
            distance, position = after
            query = query.where(
                or_(
                    member.distance > distance,
                    and_(member.distance == distance, Variant.position > position),
                )
            )
        rows = (
            await session.execute(
                query.order_by(member.distance, Variant.position).limit(limit + 1)
            )
        ).all()
        page = rows[:limit]
        refs = await _refs(session, found.grouping_id, {row.variant_number for row in page})
    items = [
        ClusterMemberRow(refs[row.variant_number], representative, row.distance) for row in page
    ]
    last = (page[-1].distance, page[-1].position) if len(rows) > limit and page else None
    return items, last


def _left_out_condition(found: VariantClustering, reason: Part) -> ColumnElement[bool]:
    """Which variants of the grouping a clustering left out for one reason (ADR-0042). It is not
    a table: it follows from the grouping, the budgets and ``min_cases``."""
    short = Variant.step_count <= found.max_steps
    if reason == "too_long":
        return Variant.step_count > found.max_steps
    if reason == "too_rare":
        return and_(short, Variant.cases < found.min_cases)
    # A variant is alone only when there are no clusters: it is the one that was left.
    if found.unavailable is None:
        return false()
    return and_(short, Variant.cases >= found.min_cases)


async def list_left_out(
    session: AsyncSession,
    clustering_id: uuid.UUID,
    reason: Part,
    *,
    after: int | None,
    limit: int,
    timeout_ms: int | None,
) -> tuple[list[RankedVariant], int | None]:
    """The variants that a clustering left out for one reason, by ranking position."""
    async with _bounded(session, timeout_ms):
        found = await _clustering(session, clustering_id)
        query = select(*_RANKED_COLUMNS).where(
            Variant.grouping_id == found.grouping_id, _left_out_condition(found, reason)
        )
        if after is not None:
            query = query.where(Variant.position > after)
        rows = (await session.execute(query.order_by(Variant.position).limit(limit + 1))).all()
        page = rows[:limit]
        names = await _names(
            session, found.grouping_id, {step for row in page for step in row.first_steps}
        )
    items = [_ranked(row, names) for row in page]
    return items, (page[-1].position if len(rows) > limit and page else None)


@dataclass(frozen=True)
class VariantDifference:
    source: RankedVariant
    target: RankedVariant
    distance: int
    changes: list[Change]
    names: dict[int, str]  # the names of every activity in the changes


async def variant_difference(
    session: AsyncSession,
    grouping_id: uuid.UUID,
    source: int,
    target: int,
    *,
    max_steps: int,
    timeout_ms: int | None,
) -> VariantDifference:
    """One shortest list of operations that turns variant ``source`` into ``target``.

    Refused above the budget of steps before anything is computed: time and memory grow with the
    product of the lengths. It is computed in a worker thread, after the reads' transaction.
    """
    async with _bounded(session, timeout_ms):
        await _grouping(session, grouping_id)
        rows = [await _variant_row(session, grouping_id, number) for number in (source, target)]
        if any(row.step_count > max_steps for row in rows):
            raise DifferenceTooLongError(
                f"A variant has more than {max_steps} steps, the limit of a difference."
            )
        refs = await _refs(session, grouping_id, {source, target})
        stored = await session.execute(
            select(Variant.number, Variant.steps).where(
                Variant.grouping_id == grouping_id, Variant.number.in_([source, target])
            )
        )
        steps: dict[int, list[int]] = {row.number: row.steps for row in stored}
        names = await _names(session, grouping_id, set(steps[source]) | set(steps[target]))
    await session.commit()  # no transaction is held while computing
    changes = await run_in_threadpool(difference, steps[source], steps[target])
    return VariantDifference(
        source=refs[source],
        target=refs[target],
        distance=sum(1 for change in changes if change.op != "keep"),
        changes=changes,
        names=names,
    )
