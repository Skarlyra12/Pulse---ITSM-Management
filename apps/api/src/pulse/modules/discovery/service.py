"""Public interface of Process Discovery (ADR-0017 to ADR-0022).

Requests, models and provenance for the HTTP API. Events are reached only through Event
Log Management's public service; the engine never sees the database.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from http import HTTPStatus
from typing import Literal

import structlog
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Connection, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from pulse.config import Settings
from pulse.errors import PulseError
from pulse.leasing import JobQueue
from pulse.modules.discovery.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    MODEL_SCHEMA_VERSION,
    ActivityNode,
    DiscoveryConfig,
    ProcessGraph,
    Projection,
    TransitionEdge,
)
from pulse.modules.discovery.engine.views import (
    Budget,
    GraphView,
    ViewFilter,
    ViewTooLargeError,
    build_view,
)
from pulse.modules.discovery.identity import cache_key
from pulse.modules.discovery.models import (
    DiscoveryJob,
    DiscoveryStatus,
    ModelActivity,
    ModelTransition,
    ProcessModel,
)
from pulse.modules.event_logs import service as event_logs
from pulse.modules.event_logs.service import (
    ActivityMatch,
    CaseCount,
    EventCursor,
    EventFacts,
    EventPair,
    Lifecycle,
)

logger = structlog.get_logger("pulse.discovery")

__all__ = [
    "DatasetTooLargeError",
    "DiscoveryJobNotFoundError",
    "ElementNotFoundError",
    "GraphViewTooLargeError",
    "ModelFacts",
    "ModelNotFoundError",
    "StoredModel",
    "ViewFilter",
    "activity_cases",
    "activity_events",
    "get_activity",
    "get_graph_view",
    "get_job",
    "get_model",
    "get_stored_model",
    "get_transition",
    "is_current",
    "list_activities",
    "list_models",
    "list_transitions",
    "node_labels",
    "read_stored_model",
    "request_discovery",
    "stored_graph",
    "transition_cases",
    "transition_pairs",
]


class DiscoveryJobNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Discovery job not found"
    code = "discovery-not-found"


class ModelNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Process model not found"
    code = "model-not-found"


class ElementNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "No such activity or transition in this model"
    code = "model-element-not-found"


class GraphViewTooLargeError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Graph view exceeds the rendering budget"
    code = "graph-view-too-large"


class DatasetTooLargeError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Dataset exceeds the discovery limit"
    code = "dataset-too-large"


# --- requests ------------------------------------------------------------------------------


async def request_discovery(
    session: AsyncSession,
    settings: Settings,
    queue: JobQueue,
    dataset_id: uuid.UUID,
    config: DiscoveryConfig,
) -> tuple[DiscoveryJob, bool]:
    """The live job for these inputs, created if needed; (job, created).

    Identical concurrent requests share one job (a partial unique index on the cache
    key), so a model is computed once. A failed job does not block a new request.
    """
    identity = await event_logs.get_dataset_identity(session, dataset_id)
    if identity.event_count > settings.discovery_max_events:
        raise DatasetTooLargeError(
            f"The dataset has {identity.event_count} events; the limit is "
            f"{settings.discovery_max_events}."
        )
    fingerprint = identity.fingerprint()
    key = cache_key(fingerprint, config)
    for _ in range(3):  # a live job can fail between our insert and our read
        job_id = uuid.uuid4()
        inserted = await session.scalar(
            pg_insert(DiscoveryJob)
            .values(
                id=job_id,
                dataset_id=dataset_id,
                status=DiscoveryStatus.PENDING,
                cache_key=key,
                dataset_fingerprint=fingerprint,
                algorithm=ALGORITHM,
                algorithm_version=ALGORITHM_VERSION,
                config=config.normalized(),
                attempts=0,
            )
            .on_conflict_do_nothing(
                index_elements=[DiscoveryJob.cache_key], index_where=text("status <> 'failed'")
            )
            .returning(DiscoveryJob.id)
        )
        await session.commit()
        if inserted is not None:
            try:
                await run_in_threadpool(queue.enqueue, job_id)
            except Exception:  # broker down: the reconciler hands the job over later
                logger.warning("discovery.enqueue_deferred", job_id=str(job_id), exc_info=True)
            return await get_job(session, job_id), True
        existing = await session.scalar(
            select(DiscoveryJob).where(
                DiscoveryJob.cache_key == key, DiscoveryJob.status != DiscoveryStatus.FAILED
            )
        )
        if existing is not None:
            return existing, False
    msg = "could not settle on a discovery job"
    raise RuntimeError(msg)


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> DiscoveryJob:
    job = await session.get(DiscoveryJob, job_id, populate_existing=True)
    if job is None:
        raise DiscoveryJobNotFoundError(f"No discovery job with id {job_id}.")
    return job


# --- models --------------------------------------------------------------------------------


async def list_models(session: AsyncSession, dataset_id: uuid.UUID) -> Sequence[ProcessModel]:
    await event_logs.get_dataset_identity(session, dataset_id)
    result = await session.scalars(
        select(ProcessModel)
        .where(ProcessModel.dataset_id == dataset_id)
        .order_by(ProcessModel.created_at.desc(), ProcessModel.id)
    )
    return result.all()


@dataclass(frozen=True)
class ModelFacts:
    model: ProcessModel
    start_activities: int
    end_activities: int


async def get_model(session: AsyncSession, model_id: uuid.UUID) -> ModelFacts:
    model = await _model(session, model_id)
    starts = await session.scalar(
        select(func.count()).where(ModelActivity.model_id == model_id, ModelActivity.starts > 0)
    )
    ends = await session.scalar(
        select(func.count()).where(ModelActivity.model_id == model_id, ModelActivity.ends > 0)
    )
    return ModelFacts(model, int(starts or 0), int(ends or 0))


async def _model(session: AsyncSession, model_id: uuid.UUID) -> ProcessModel:
    model = await session.get(ProcessModel, model_id)
    if model is None:
        raise ModelNotFoundError(f"No process model with id {model_id}.")
    return model


async def list_activities(
    session: AsyncSession,
    model_id: uuid.UUID,
    *,
    after_rank: int | None,
    limit: int,
    boundary: str | None = None,
) -> tuple[Sequence[ModelActivity], int | None]:
    """Activities, most frequent first. ``boundary`` keeps observed starts or ends."""
    await _model(session, model_id)
    query = select(ModelActivity).where(ModelActivity.model_id == model_id)
    if boundary == "start":
        query = query.where(ModelActivity.starts > 0)
    elif boundary == "end":
        query = query.where(ModelActivity.ends > 0)
    if after_rank is not None:
        query = query.where(ModelActivity.rank > after_rank)
    rows = (await session.scalars(query.order_by(ModelActivity.rank).limit(limit + 1))).all()
    page = rows[:limit]
    return page, (page[-1].rank if len(rows) > limit and page else None)


async def list_transitions(
    session: AsyncSession, model_id: uuid.UUID, *, after_rank: int | None, limit: int
) -> tuple[list[tuple[ModelTransition, ModelActivity, ModelActivity]], int | None]:
    """Transitions with their endpoints, most frequent first."""
    await _model(session, model_id)
    source, target = aliased(ModelActivity), aliased(ModelActivity)
    query = (
        select(ModelTransition, source, target)
        .join(
            source,
            (source.model_id == ModelTransition.model_id)
            & (source.node_id == ModelTransition.source_node_id),
        )
        .join(
            target,
            (target.model_id == ModelTransition.model_id)
            & (target.node_id == ModelTransition.target_node_id),
        )
        .where(ModelTransition.model_id == model_id)
    )
    if after_rank is not None:
        query = query.where(ModelTransition.rank > after_rank)
    rows = (await session.execute(query.order_by(ModelTransition.rank).limit(limit + 1))).all()
    page = [(edge, source_node, target_node) for edge, source_node, target_node in rows[:limit]]
    return page, (page[-1][0].rank if len(rows) > limit and page else None)


async def get_activity(
    session: AsyncSession, model_id: uuid.UUID, node_id: uuid.UUID
) -> ModelActivity:
    await _model(session, model_id)
    node = await session.get(ModelActivity, (model_id, node_id))
    if node is None:
        raise ElementNotFoundError(f"Model {model_id} has no activity {node_id}.")
    return node


async def get_transition(
    session: AsyncSession, model_id: uuid.UUID, edge_id: uuid.UUID
) -> tuple[ModelTransition, ModelActivity, ModelActivity]:
    await _model(session, model_id)
    edge = await session.get(ModelTransition, (model_id, edge_id))
    if edge is None:
        raise ElementNotFoundError(f"Model {model_id} has no transition {edge_id}.")
    source = await session.get(ModelActivity, (model_id, edge.source_node_id))
    target = await session.get(ModelActivity, (model_id, edge.target_node_id))
    if source is None or target is None:  # impossible: foreign keys
        raise ElementNotFoundError(f"Model {model_id} has no transition {edge_id}.")
    return edge, source, target


async def stored_graph(session: AsyncSession, model_id: uuid.UUID) -> ProcessGraph:
    """Rebuild the engine's graph from the stored rows: its checksum must match."""
    return await _graph_of(session, await _model(session, model_id))


async def _graph_of(session: AsyncSession, model: ProcessModel) -> ProcessGraph:
    model_id = model.id
    # Plain columns, not ORM entities: a large model has up to 100,000 rows, and building
    # an entity for each dominated the cost of every view of it.
    nodes = await session.execute(
        select(
            ModelActivity.node_id,
            ModelActivity.activity,
            ModelActivity.lifecycle,
            ModelActivity.occurrences,
            ModelActivity.cases,
            ModelActivity.starts,
            ModelActivity.ends,
        )
        .where(ModelActivity.model_id == model_id)
        .order_by(ModelActivity.position)
    )
    edges = await session.execute(
        select(
            ModelTransition.edge_id,
            ModelTransition.source_node_id,
            ModelTransition.target_node_id,
            ModelTransition.occurrences,
            ModelTransition.cases,
        )
        .where(ModelTransition.model_id == model_id)
        .order_by(ModelTransition.position)
    )
    return ProcessGraph(
        config=DiscoveryConfig(Projection(model.config["projection"])),
        events=model.events,
        cases=model.cases,
        nodes=tuple(ActivityNode(*row) for row in nodes),
        edges=tuple(TransitionEdge(*row) for row in edges),
        algorithm_version=model.algorithm_version,
        schema_version=model.schema_version,
    )


async def node_labels(
    session: AsyncSession, model_id: uuid.UUID
) -> dict[uuid.UUID, tuple[str, str | None]]:
    """Every activity node of a model: its activity and lifecycle, by node ID."""
    await _model(session, model_id)
    rows = await session.execute(
        select(ModelActivity.node_id, ModelActivity.activity, ModelActivity.lifecycle).where(
            ModelActivity.model_id == model_id
        )
    )
    return {node_id: (activity, lifecycle) for node_id, activity, lifecycle in rows}


@dataclass(frozen=True)
class StoredModel:
    """A stored model as other modules read it (Process Analytics): its identity, the
    versions that made it, and its graph, nodes and edges in canonical order."""

    id: uuid.UUID
    dataset_id: uuid.UUID
    dataset_fingerprint: str
    checksum: str
    algorithm: str
    algorithm_version: str
    schema_version: int
    graph: ProcessGraph


def _stored(model: ProcessModel, graph: ProcessGraph) -> StoredModel:
    return StoredModel(
        id=model.id,
        dataset_id=model.dataset_id,
        dataset_fingerprint=model.dataset_fingerprint,
        checksum=model.checksum,
        algorithm=model.algorithm,
        algorithm_version=model.algorithm_version,
        schema_version=model.schema_version,
        graph=graph,
    )


async def get_stored_model(session: AsyncSession, model_id: uuid.UUID) -> StoredModel:
    model = await _model(session, model_id)
    return _stored(model, await _graph_of(session, model))


def read_stored_model(connection: Connection, model_id: uuid.UUID) -> StoredModel | None:
    """The same, read synchronously for workers; None when the model does not exist."""
    model = connection.execute(
        select(
            ProcessModel.id,
            ProcessModel.dataset_id,
            ProcessModel.dataset_fingerprint,
            ProcessModel.checksum,
            ProcessModel.algorithm,
            ProcessModel.algorithm_version,
            ProcessModel.schema_version,
            ProcessModel.config,
            ProcessModel.events,
            ProcessModel.cases,
        ).where(ProcessModel.id == model_id)
    ).one_or_none()
    if model is None:
        return None
    nodes = connection.execute(
        select(
            ModelActivity.node_id,
            ModelActivity.activity,
            ModelActivity.lifecycle,
            ModelActivity.occurrences,
            ModelActivity.cases,
            ModelActivity.starts,
            ModelActivity.ends,
        )
        .where(ModelActivity.model_id == model_id)
        .order_by(ModelActivity.position)
    )
    edges = connection.execute(
        select(
            ModelTransition.edge_id,
            ModelTransition.source_node_id,
            ModelTransition.target_node_id,
            ModelTransition.occurrences,
            ModelTransition.cases,
        )
        .where(ModelTransition.model_id == model_id)
        .order_by(ModelTransition.position)
    )
    graph = ProcessGraph(
        config=DiscoveryConfig(Projection(model.config["projection"])),
        events=model.events,
        cases=model.cases,
        nodes=tuple(ActivityNode(*row) for row in nodes),
        edges=tuple(TransitionEdge(*row) for row in edges),
        algorithm_version=model.algorithm_version,
        schema_version=model.schema_version,
    )
    return StoredModel(
        id=model.id,
        dataset_id=model.dataset_id,
        dataset_fingerprint=model.dataset_fingerprint,
        checksum=model.checksum,
        algorithm=model.algorithm,
        algorithm_version=model.algorithm_version,
        schema_version=model.schema_version,
        graph=graph,
    )


async def get_graph_view(
    session: AsyncSession, settings: Settings, model_id: uuid.UUID, view_filter: ViewFilter
) -> tuple[ProcessModel, GraphView]:
    """A filtered, bounded view of a stored model (ADR-0023). Refused, never truncated,
    when it exceeds the rendering budget; the refusal carries a filter that fits."""
    model = await _model(session, model_id)
    graph = await _graph_of(session, model)
    budget = Budget(settings.graph_view_max_activities, settings.graph_view_max_transitions)
    try:
        return model, build_view(model_id, graph, view_filter, budget)
    except ViewTooLargeError as refused:
        raise GraphViewTooLargeError(
            f"This view would show {refused.visible_nodes} activities and "
            f"{refused.visible_edges} transitions; at most {budget.max_activities} and "
            f"{budget.max_transitions} can be drawn. Raise the thresholds, or use the "
            "activity and transition tables.",
            extensions={
                "visible_activities": refused.visible_nodes,
                "visible_transitions": refused.visible_edges,
                "max_activities": budget.max_activities,
                "max_transitions": budget.max_transitions,
                "suggested_filter": refused.suggestion.normalized(),
                "suggested_visible_activities": refused.suggested_nodes,
                "suggested_visible_transitions": refused.suggested_edges,
            },
        ) from None


def is_current(model: ProcessModel) -> bool:
    """Computed by the running algorithm version and model schema."""
    return (
        model.algorithm_version == ALGORITHM_VERSION
        and model.schema_version == MODEL_SCHEMA_VERSION
    )


# --- provenance ----------------------------------------------------------------------------


async def _activity(
    session: AsyncSession, model_id: uuid.UUID, node_id: uuid.UUID
) -> tuple[ProcessModel, ActivityMatch]:
    node = await get_activity(session, model_id, node_id)
    model = await _model(session, model_id)
    return model, _match(model, node)


def _match(model: ProcessModel, node: ModelActivity) -> ActivityMatch:
    """The same projection as the model: provenance selects exactly the counted events."""
    if model.config["projection"] == Projection.ACTIVITY:
        return ActivityMatch(node.activity, any_lifecycle=True)
    return ActivityMatch(node.activity, Lifecycle(node.lifecycle) if node.lifecycle else None)


@dataclass(frozen=True)
class _TransitionQuery:
    model: ProcessModel
    source: ActivityMatch
    target: ActivityMatch
    drive_from: Literal["source", "target"]


async def _transition(
    session: AsyncSession, model_id: uuid.UUID, edge_id: uuid.UUID
) -> _TransitionQuery:
    _edge, source, target = await get_transition(session, model_id, edge_id)
    model = await _model(session, model_id)
    # Scan the rarer end's events (ADR-0020): measured 665 ms -> 0.1 ms for a rare
    # transition out of an activity with 400,000 events.
    drive_from: Literal["source", "target"] = (
        "target" if target.occurrences < source.occurrences else "source"
    )
    return _TransitionQuery(model, _match(model, source), _match(model, target), drive_from)


async def activity_events(
    session: AsyncSession,
    settings: Settings,
    model_id: uuid.UUID,
    node_id: uuid.UUID,
    *,
    after: EventCursor | None,
    limit: int,
) -> tuple[list[EventFacts], EventCursor | None]:
    model, match = await _activity(session, model_id, node_id)
    return await event_logs.activity_events(
        session,
        model.dataset_id,
        match,
        after=after,
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )


async def activity_cases(
    session: AsyncSession,
    settings: Settings,
    model_id: uuid.UUID,
    node_id: uuid.UUID,
    *,
    after: str | None,
    limit: int,
) -> tuple[list[CaseCount], str | None]:
    model, match = await _activity(session, model_id, node_id)
    return await event_logs.activity_cases(
        session,
        model.dataset_id,
        match,
        after=after,
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )


async def transition_pairs(
    session: AsyncSession,
    settings: Settings,
    model_id: uuid.UUID,
    edge_id: uuid.UUID,
    *,
    after: EventCursor | None,
    limit: int,
) -> tuple[list[EventPair], EventCursor | None]:
    query = await _transition(session, model_id, edge_id)
    return await event_logs.transition_pairs(
        session,
        query.model.dataset_id,
        query.source,
        query.target,
        after=after,
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
        drive_from=query.drive_from,
    )


async def transition_cases(
    session: AsyncSession,
    settings: Settings,
    model_id: uuid.UUID,
    edge_id: uuid.UUID,
    *,
    after: str | None,
    limit: int,
) -> tuple[list[CaseCount], str | None]:
    query = await _transition(session, model_id, edge_id)
    return await event_logs.transition_cases(
        session,
        query.model.dataset_id,
        query.source,
        query.target,
        after=after,
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
        drive_from=query.drive_from,
    )
