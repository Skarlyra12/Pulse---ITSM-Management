"""Public interface of Process Analytics (ADR-0028 to ADR-0032).

Requests, results, rankings, overlays and provenance for the HTTP API. Events and models
are reached only through the public services of Event Log Management and Process
Discovery; the engine never sees the database.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from typing import Any, Literal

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
from pulse.modules.analytics.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    SUPPORTED_MODELS,
    AnalyticsConfig,
    CaseStatus,
    ExecutionStatus,
)
from pulse.modules.analytics.engine.bottlenecks import STATISTICS
from pulse.modules.analytics.identity import cache_key
from pulse.modules.analytics.models import (
    ActivityMetricRow,
    AnalyticsJob,
    AnalyticsResult,
    AnalyticsStatus,
    CaseRow,
    ExecutionRow,
    ReworkRow,
    TransitionMetricRow,
)
from pulse.modules.discovery import service as discovery
from pulse.modules.event_logs import service as event_logs
from pulse.modules.event_logs.service import EventCursor, EventPair

logger = structlog.get_logger("pulse.analytics")

__all__ = [
    "AnalyticsJobNotFoundError",
    "AnalyticsResultNotFoundError",
    "BottleneckPage",
    "DatasetTooLargeError",
    "ModelNotSupportedError",
    "Overlay",
    "UnknownActivityError",
    "activity_metric",
    "bottlenecks",
    "case_contributions",
    "executions",
    "get_job",
    "get_result",
    "list_activities",
    "list_results",
    "list_transitions",
    "overlay",
    "request_analytics",
    "rework_cases",
    "transition_metric",
    "transition_pairs",
]


class AnalyticsJobNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Analytics job not found"
    code = "analytics-job-not-found"


class AnalyticsResultNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Analytics result not found"
    code = "analytics-not-found"


class ModelNotSupportedError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Model not supported by this analytics version"
    code = "model-not-supported"


class UnknownActivityError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Activity not in the model"
    code = "unknown-activity"


class DatasetTooLargeError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Dataset exceeds the analytics limit"
    code = "dataset-too-large"


# --- requests ------------------------------------------------------------------------------


async def request_analytics(
    session: AsyncSession,
    settings: Settings,
    queue: JobQueue,
    model_id: uuid.UUID,
    config: AnalyticsConfig,
) -> tuple[AnalyticsJob, bool]:
    """The live job for these inputs, created if needed; (job, created).

    Identical concurrent requests share one job (a partial unique index on the cache key).
    A failed job does not block a new request.
    """
    model = (await discovery.get_model(session, model_id)).model
    if (model.algorithm, model.algorithm_version, model.schema_version) not in SUPPORTED_MODELS:
        raise ModelNotSupportedError(
            f"The model was made by {model.algorithm} {model.algorithm_version} (schema "
            f"{model.schema_version}); {ALGORITHM} {ALGORITHM_VERSION} reads directly-follows "
            "graphs from dfg 1.0.0. Discover the model again."
        )
    identity = await event_logs.get_dataset_identity(session, model.dataset_id)
    if identity.event_count > settings.analytics_max_events:
        raise DatasetTooLargeError(
            f"The dataset has {identity.event_count} events; the limit is "
            f"{settings.analytics_max_events}."
        )
    names = {activity for activity, _ in (await discovery.node_labels(session, model_id)).values()}
    declared = (*config.completion.end_activities, *config.completion.start_activities)
    unknown = {name for name in declared if name not in names}
    if unknown:
        # ADR-0009: the count only; no submitted text, nor anything derived from it.
        count = len(unknown)
        if count == 1:
            detail = "1 declared activity is not an activity of this model."
        else:
            detail = f"{count} declared activities are not activities of this model."
        raise UnknownActivityError(detail, extensions={"unknown_activity_count": count})
    fingerprint = identity.fingerprint()
    key = cache_key(fingerprint, model.id, model.checksum, config)
    for _ in range(3):  # a live job can fail between our insert and our read
        job_id = uuid.uuid4()
        inserted = await session.scalar(
            pg_insert(AnalyticsJob)
            .values(
                id=job_id,
                dataset_id=model.dataset_id,
                model_id=model.id,
                status=AnalyticsStatus.PENDING,
                cache_key=key,
                dataset_fingerprint=fingerprint,
                model_checksum=model.checksum,
                algorithm=ALGORITHM,
                algorithm_version=ALGORITHM_VERSION,
                config=config.normalized(),
                attempts=0,
            )
            .on_conflict_do_nothing(
                index_elements=[AnalyticsJob.cache_key], index_where=text("status <> 'failed'")
            )
            .returning(AnalyticsJob.id)
        )
        await session.commit()
        if inserted is not None:
            try:
                await run_in_threadpool(queue.enqueue, job_id)
            except Exception:  # broker down: the reconciler hands the job over later
                logger.warning("analytics.enqueue_deferred", job_id=str(job_id), exc_info=True)
            return await get_job(session, job_id), True
        existing = await session.scalar(
            select(AnalyticsJob).where(
                AnalyticsJob.cache_key == key, AnalyticsJob.status != AnalyticsStatus.FAILED
            )
        )
        if existing is not None:
            return existing, False
    msg = "could not settle on an analytics job"
    raise RuntimeError(msg)


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> AnalyticsJob:
    job = await session.get(AnalyticsJob, job_id, populate_existing=True)
    if job is None:
        raise AnalyticsJobNotFoundError(f"No analytics job with id {job_id}.")
    return job


# --- results -------------------------------------------------------------------------------


async def list_results(session: AsyncSession, model_id: uuid.UUID) -> Sequence[AnalyticsResult]:
    await discovery.get_model(session, model_id)
    rows = await session.scalars(
        select(AnalyticsResult)
        .where(AnalyticsResult.model_id == model_id)
        .order_by(AnalyticsResult.created_at.desc(), AnalyticsResult.id)
    )
    return rows.all()


async def get_result(session: AsyncSession, result_id: uuid.UUID) -> AnalyticsResult:
    result = await session.get(AnalyticsResult, result_id)
    if result is None:
        raise AnalyticsResultNotFoundError(f"No analytics result with id {result_id}.")
    return result


@dataclass(frozen=True)
class NodeRef:
    id: uuid.UUID
    activity: str
    lifecycle: str | None


async def _nodes(session: AsyncSession, result: AnalyticsResult) -> dict[uuid.UUID, NodeRef]:
    labels = await discovery.node_labels(session, result.model_id)
    return {
        node: NodeRef(node, activity, lifecycle) for node, (activity, lifecycle) in labels.items()
    }


async def list_transitions(
    session: AsyncSession, result_id: uuid.UUID, *, after_position: int | None, limit: int
) -> tuple[list[tuple[TransitionMetricRow, NodeRef, NodeRef]], int | None]:
    """Transition metrics in the model's canonical order."""
    result = await get_result(session, result_id)
    query = select(TransitionMetricRow).where(TransitionMetricRow.result_id == result_id)
    if after_position is not None:
        query = query.where(TransitionMetricRow.position > after_position)
    rows = (
        await session.scalars(query.order_by(TransitionMetricRow.position).limit(limit + 1))
    ).all()
    nodes = await _nodes(session, result)
    page = [(row, nodes[row.source_node_id], nodes[row.target_node_id]) for row in rows[:limit]]
    return page, (page[-1][0].position if len(rows) > limit and page else None)


async def transition_metric(
    session: AsyncSession, result_id: uuid.UUID, edge_id: uuid.UUID
) -> tuple[AnalyticsResult, TransitionMetricRow, NodeRef, NodeRef]:
    result = await get_result(session, result_id)
    row = await session.get(TransitionMetricRow, (result_id, edge_id))
    if row is None:
        raise discovery.ElementNotFoundError(
            f"Model {result.model_id} has no transition {edge_id}."
        )
    nodes = await _nodes(session, result)
    return result, row, nodes[row.source_node_id], nodes[row.target_node_id]


async def list_activities(
    session: AsyncSession, result_id: uuid.UUID, *, after_position: int | None, limit: int
) -> tuple[list[tuple[ActivityMetricRow, list[NodeRef]]], int | None]:
    """Activity metrics, by activity name in byte order, each with the model's nodes of it."""
    result = await get_result(session, result_id)
    query = select(ActivityMetricRow).where(ActivityMetricRow.result_id == result_id)
    if after_position is not None:
        query = query.where(ActivityMetricRow.position > after_position)
    rows = (
        await session.scalars(query.order_by(ActivityMetricRow.position).limit(limit + 1))
    ).all()
    by_activity: dict[str, list[NodeRef]] = {}
    for node in sorted((await _nodes(session, result)).values(), key=lambda n: n.lifecycle or ""):
        by_activity.setdefault(node.activity, []).append(node)
    page = [(row, by_activity.get(row.activity, [])) for row in rows[:limit]]
    return page, (page[-1][0].position if len(rows) > limit and page else None)


async def activity_metric(
    session: AsyncSession, result_id: uuid.UUID, node_id: uuid.UUID
) -> tuple[AnalyticsResult, NodeRef, ActivityMetricRow]:
    """The metrics of a model node's activity (every lifecycle node of it shares them)."""
    result = await get_result(session, result_id)
    node = await discovery.get_activity(session, result.model_id, node_id)
    row = await session.get(ActivityMetricRow, (result_id, node.activity))
    if row is None:  # impossible: every activity of the events has a row
        raise discovery.ElementNotFoundError(f"No metrics for activity {node.activity!r}.")
    return result, NodeRef(node.node_id, node.activity, node.lifecycle), row


# --- bottleneck indicators -----------------------------------------------------------------


@dataclass(frozen=True)
class RankedTransition:
    rank: int
    tied: bool
    value: int
    metric: TransitionMetricRow
    source: NodeRef
    target: NodeRef


@dataclass(frozen=True)
class BottleneckPage:
    statistic: str
    min_samples: int
    considered: int  # transitions of the model
    ranked: int  # transitions with at least min_samples pairs
    below_min_samples: int
    items: list[RankedTransition]


async def bottlenecks(
    session: AsyncSession, result_id: uuid.UUID, *, statistic: str, min_samples: int, limit: int
) -> BottleneckPage:
    """Transitions ranked by a statistic of their elapsed time (ADR-0031).

    The rule of ``engine.bottlenecks.rank``, in SQL: highest value first, then more pairs,
    then canonical order; equal values share a competition rank and are marked tied.
    """
    if statistic not in STATISTICS:
        raise ValueError(statistic)
    result = await get_result(session, result_id)
    table = TransitionMetricRow
    value = {
        "median": table.median_us,
        "p90": table.p90_us,
        "p95": table.p95_us,
        "mean": table.mean_us,
        "total": table.total_us,
    }[statistic]
    candidates = (
        select(
            table.edge_id,
            value.label("value"),
            func.rank().over(order_by=value.desc()).label("rank"),
            func.count().over(partition_by=value).label("same"),
        )
        .where(table.result_id == result_id, table.pairs >= min_samples)
        .subquery()
    )
    ranked_rows = (
        await session.execute(
            select(table, candidates.c.value, candidates.c.rank, candidates.c.same)
            .join(
                candidates, (table.edge_id == candidates.c.edge_id) & (table.result_id == result_id)
            )
            .order_by(candidates.c.value.desc(), table.pairs.desc(), table.position)
            .limit(limit)
        )
    ).all()
    counts = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(table.pairs >= min_samples),
            ).where(table.result_id == result_id)
        )
    ).one()
    nodes = await _nodes(session, result)
    items = [
        RankedTransition(
            rank=int(rank),
            tied=int(same) > 1,
            value=int(found_value),
            metric=row,
            source=nodes[row.source_node_id],
            target=nodes[row.target_node_id],
        )
        for row, found_value, rank, same in ranked_rows
    ]
    considered, kept = int(counts[0]), int(counts[1])
    return BottleneckPage(statistic, min_samples, considered, kept, considered - kept, items)


# --- overlay on a graph view ---------------------------------------------------------------


@dataclass(frozen=True)
class Overlay:
    result: AnalyticsResult
    view: Any  # the discovery GraphView the overlay is scoped to
    filter: dict[str, int]
    activities: list[tuple[NodeRef, ActivityMetricRow]]
    transitions: list[TransitionMetricRow]


async def overlay(
    session: AsyncSession,
    settings: Settings,
    result_id: uuid.UUID,
    min_activity_occurrences: int,
    min_transition_occurrences: int,
) -> Overlay:
    """Metrics of exactly the elements a graph view shows (ADR-0032).

    The view is the one ``GET /models/{id}/graph`` returns for the same thresholds,
    refused the same way when too large; nothing outside it is sent.
    """
    result = await get_result(session, result_id)
    view_filter = discovery.ViewFilter(min_activity_occurrences, min_transition_occurrences)
    _model, view = await discovery.get_graph_view(session, settings, result.model_id, view_filter)
    shown_nodes = [NodeRef(v.node.id, v.node.activity, v.node.lifecycle) for v in view.nodes]
    names = sorted({node.activity for node in shown_nodes}, key=str.encode)
    metrics = {
        row.activity: row
        for row in (
            await session.scalars(
                select(ActivityMetricRow).where(
                    ActivityMetricRow.result_id == result_id, ActivityMetricRow.activity.in_(names)
                )
            )
        ).all()
    }
    edge_ids = [edge.id for edge in view.edges]
    transitions = (
        (
            await session.scalars(
                select(TransitionMetricRow)
                .where(
                    TransitionMetricRow.result_id == result_id,
                    TransitionMetricRow.edge_id.in_(edge_ids),
                )
                .order_by(TransitionMetricRow.position)
            )
        ).all()
        if edge_ids
        else []
    )
    return Overlay(
        result=result,
        view=view,
        filter=view_filter.normalized(),
        activities=[(node, metrics[node.activity]) for node in shown_nodes],
        transitions=list(transitions),
    )


# --- provenance ----------------------------------------------------------------------------

CaseOrder = Literal["case", "longest"]


async def _bounded(session: AsyncSession, timeout_ms: int | None, query: Any) -> Sequence[Any]:
    """Run a drill-down list query under the provenance statement timeout (this
    transaction only), with the same problem as the event provenance queries (ADR-0030).
    The API always passes the timeout; offline callers (the benchmark) may leave it out."""
    if timeout_ms is not None:
        await session.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))
    try:
        return (await session.scalars(query)).all()
    except DBAPIError as exc:
        if isinstance(exc.orig, QueryCanceled):
            raise event_logs.ProvenanceTimeoutError(
                f"The query was stopped after {timeout_ms} ms; try a smaller page or a filter."
            ) from exc
        raise


async def case_contributions(
    session: AsyncSession,
    result_id: uuid.UUID,
    *,
    status: str | None,
    rework_only: bool,
    order: CaseOrder,
    after: list[Any] | None,
    limit: int,
    timeout_ms: int | None = None,
) -> tuple[Sequence[CaseRow], list[Any] | None]:
    """The per-case observations behind case throughput, spans and rework."""
    await get_result(session, result_id)
    if status is not None and status not in CaseStatus.ALL:
        raise ValueError(status)
    query = select(CaseRow).where(CaseRow.result_id == result_id)
    if status is not None:
        query = query.where(CaseRow.status == status)
    if rework_only:
        query = query.where(CaseRow.rework_executions > 0)
    if order == "longest":
        if after is not None:
            span, case_id = after
            query = query.where(
                (CaseRow.span_us < span) | ((CaseRow.span_us == span) & (CaseRow.case_id > case_id))
            )
        query = query.order_by(CaseRow.span_us.desc(), CaseRow.case_id)
    else:
        if after is not None:
            query = query.where(CaseRow.case_id > after[0])
        query = query.order_by(CaseRow.case_id)
    rows = await _bounded(session, timeout_ms, query.limit(limit + 1))
    page = rows[:limit]
    if len(rows) <= limit or not page:
        return page, None
    last = page[-1]
    return page, ([last.span_us, last.case_id] if order == "longest" else [last.case_id])


async def executions(
    session: AsyncSession,
    result_id: uuid.UUID,
    node_id: uuid.UUID,
    *,
    status: str | None,
    after_position: int | None,
    limit: int,
    timeout_ms: int | None = None,
) -> tuple[NodeRef, Sequence[ExecutionRow], int | None]:
    """Paired executions and unpairable lifecycle events of a node's activity."""
    result, node, _metric = await activity_metric(session, result_id, node_id)
    statuses = {
        ExecutionStatus.PAIRED,
        ExecutionStatus.MISSING_START,
        ExecutionStatus.MISSING_COMPLETE,
        ExecutionStatus.AMBIGUOUS,
    }
    if status is not None and status not in statuses:
        raise ValueError(status)
    query = select(ExecutionRow).where(
        ExecutionRow.result_id == result.id, ExecutionRow.activity == node.activity
    )
    if status is not None:
        query = query.where(ExecutionRow.status == status)
    if after_position is not None:
        query = query.where(ExecutionRow.position > after_position)
    rows = await _bounded(
        session, timeout_ms, query.order_by(ExecutionRow.position).limit(limit + 1)
    )
    page = rows[:limit]
    return node, page, (page[-1].position if len(rows) > limit and page else None)


async def rework_cases(
    session: AsyncSession,
    result_id: uuid.UUID,
    node_id: uuid.UUID,
    *,
    after: str | None,
    limit: int,
    timeout_ms: int | None = None,
) -> tuple[NodeRef, Sequence[ReworkRow], str | None]:
    """Cases in which a node's activity was executed more than once, by case ID."""
    result, node, _metric = await activity_metric(session, result_id, node_id)
    query = select(ReworkRow).where(
        ReworkRow.result_id == result.id, ReworkRow.activity == node.activity
    )
    if after is not None:
        query = query.where(ReworkRow.case_id > after)
    rows = await _bounded(session, timeout_ms, query.order_by(ReworkRow.case_id).limit(limit + 1))
    page = rows[:limit]
    return node, page, (page[-1].case_id if len(rows) > limit and page else None)


async def transition_pairs(
    session: AsyncSession,
    settings: Settings,
    result_id: uuid.UUID,
    edge_id: uuid.UUID,
    *,
    after: EventCursor | None,
    limit: int,
) -> tuple[list[tuple[EventPair, int]], EventCursor | None]:
    """The adjacent event pairs behind a transition's elapsed times, each with its value.

    The pairs are discovery's own provenance of the transition (ADR-0020): the same
    adjacency, so they are exactly the pairs the statistics were computed from.
    """
    result = await get_result(session, result_id)
    pairs, cursor = await discovery.transition_pairs(
        session, settings, result.model_id, edge_id, after=after, limit=limit
    )
    return [
        (pair, _microseconds(pair.target.timestamp - pair.source.timestamp)) for pair in pairs
    ], cursor


def _microseconds(delta: timedelta) -> int:
    """Exact: a timedelta holds whole microseconds."""
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds
