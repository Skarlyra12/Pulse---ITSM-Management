"""HTTP routes of Process Discovery."""

import re
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BeforeValidator
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import ResourceNames, Settings
from pulse.database import get_session
from pulse.dependencies import get_app_settings
from pulse.errors import ProblemDetail
from pulse.leasing import JobQueue
from pulse.modules.discovery import service
from pulse.modules.discovery.engine import DiscoveryConfig
from pulse.modules.discovery.engine.views import VIEW_CONTRACT_VERSION, ViewFilter
from pulse.modules.discovery.jobs import DiscoveryQueue
from pulse.modules.discovery.models import DiscoveryStatus, ModelActivity, ModelTransition
from pulse.modules.discovery.schemas import (
    ActivityPage,
    ActivityRef,
    ActivityView,
    CaseCountPage,
    CaseCountView,
    DiscoveryJobView,
    DiscoveryRequest,
    EventPairPage,
    EventPairView,
    GraphViewResponse,
    GraphViewTooLarge,
    ProcessModelSummary,
    ProcessModelView,
    ProvenanceEvent,
    ProvenanceEventPage,
    TransitionPage,
    TransitionView,
    ViewActivity,
    ViewBudget,
    ViewCounts,
    ViewFilterView,
    ViewTransition,
)
from pulse.modules.event_logs.service import EventCursor
from pulse.pagination import (
    INT32_MAX,
    InvalidCursorError,
    cursor_scope,
    decode_cursor,
    encode_cursor,
)
from pulse.pseudonyms import ResourceLabel, resource_labels

router = APIRouter(prefix="/api/v1", tags=["discovery"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Cursor = Annotated[str | None, Query(max_length=8192)]
Limit = Annotated[int, Query(ge=1, le=500)]

_PLAIN_COUNT = re.compile(r"[1-9][0-9]{0,9}")


def _plain_count(value: object) -> object:
    """The web reads thresholds from shared URLs by this same rule (ADR-0026, F-14)."""
    if isinstance(value, str) and not _PLAIN_COUNT.fullmatch(value):
        raise ValueError(
            "a threshold is written as plain decimal digits: no sign, space, separator, "
            "decimal point or leading zero"
        )
    return value


# Query first: the bounds then appear in the OpenAPI schema as minimum and maximum.
Threshold = Annotated[
    int,
    Query(
        ge=1,
        le=2**31 - 1,
        description="An absolute count from 1 to 2,147,483,647, written as plain decimal digits.",
    ),
    BeforeValidator(_plain_count),
]


def get_discovery_queue(request: Request) -> JobQueue:
    return DiscoveryQueue(request.app.state.celery)


Queue = Annotated[JobQueue, Depends(get_discovery_queue)]


def _ref(node: ModelActivity) -> ActivityRef:
    return ActivityRef(id=node.node_id, activity=node.activity, lifecycle=node.lifecycle)


def _transition_view(
    edge: ModelTransition, source: ModelActivity, target: ModelActivity
) -> TransitionView:
    return TransitionView(
        id=edge.edge_id,
        rank=edge.rank,
        source=_ref(source),
        target=_ref(target),
        occurrences=edge.occurrences,
        cases=edge.cases,
    )


def _rank(cursor: str | None, scope: str) -> int | None:
    if cursor is None:
        return None
    (rank,) = decode_cursor(cursor, 1, scope=scope)
    if not isinstance(rank, int) or isinstance(rank, bool) or not 0 <= rank <= INT32_MAX:
        raise InvalidCursorError("The cursor is not one this API issued.")
    return rank


def _case(cursor: str | None, scope: str) -> str | None:
    if cursor is None:
        return None
    (case_id,) = decode_cursor(cursor, 1, scope=scope)
    if not isinstance(case_id, str):
        raise InvalidCursorError("The cursor is not one this API issued.")
    return case_id


async def _labels(session: AsyncSession, settings: Settings, model_id: uuid.UUID) -> ResourceLabel:
    """How the resources of a model's events are shown. A pseudonym depends on the dataset,
    which those events do not carry, so it is read only when names are pseudonymised."""
    dataset_id = None
    if settings.resource_names is ResourceNames.PSEUDONYMISED:
        dataset_id = (await service.get_model(session, model_id)).model.dataset_id
    return resource_labels(settings, dataset_id)


@router.post(
    "/datasets/{dataset_id}/discoveries",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Discover a process model from a dataset",
    description=(
        "Returns the job for this dataset, algorithm and configuration: a new one (202), "
        "one already pending or running (202), or the completed one whose model already "
        "exists (200). Identical requests never compute a model twice. Poll the job at "
        "`Location`."
    ),
    responses={status.HTTP_200_OK: {"model": DiscoveryJobView, "description": "Already computed."}},
)
async def request_discovery(
    dataset_id: uuid.UUID,
    body: DiscoveryRequest,
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
) -> DiscoveryJobView:
    job, created = await service.request_discovery(
        session, settings, queue, dataset_id, DiscoveryConfig(body.projection)
    )
    if not created and job.status == DiscoveryStatus.COMPLETED:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = f"{router.prefix}/discoveries/{job.id}"
    return DiscoveryJobView.of(job)


@router.get("/discoveries/{job_id}", summary="Discovery job status")
async def get_discovery(job_id: uuid.UUID, session: Session) -> DiscoveryJobView:
    return DiscoveryJobView.of(await service.get_job(session, job_id))


@router.get("/datasets/{dataset_id}/models", summary="Process models of a dataset, newest first")
async def list_models(dataset_id: uuid.UUID, session: Session) -> list[ProcessModelSummary]:
    return [
        ProcessModelSummary.of(model, service.is_current(model))
        for model in await service.list_models(session, dataset_id)
    ]


@router.get("/models/{model_id}", summary="A process model's identity and totals")
async def get_model(model_id: uuid.UUID, session: Session) -> ProcessModelView:
    facts = await service.get_model(session, model_id)
    summary = ProcessModelSummary.of(facts.model, service.is_current(facts.model))
    return ProcessModelView(
        **summary.model_dump(),
        dataset_fingerprint=facts.model.dataset_fingerprint,
        start_activities=facts.start_activities,
        end_activities=facts.end_activities,
    )


@router.get(
    "/models/{model_id}/graph",
    summary="A filtered, bounded view of a model, for drawing",
    description=(
        "Activities and transitions to draw, with the model's own identities and counts. "
        "Thresholds are absolute counts. The response says what is hidden and why; "
        "`complete` is true only when nothing is. A view larger than the rendering budget "
        "is refused with `graph-view-too-large` and a filter that fits, never truncated. "
        "Edges are observed successions, not causality."
    ),
    responses={
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": GraphViewTooLarge | ProblemDetail,
            "description": "Too large to draw (`graph-view-too-large`), or an invalid filter.",
        }
    },
)
async def get_graph_view(
    model_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    min_activity_occurrences: Threshold = 1,
    min_transition_occurrences: Threshold = 1,
) -> GraphViewResponse:
    view_filter = ViewFilter(min_activity_occurrences, min_transition_occurrences)
    model, view = await service.get_graph_view(session, settings, model_id, view_filter)
    return GraphViewResponse(
        view_id=view.view_id,
        contract_version=VIEW_CONTRACT_VERSION,
        model_id=model.id,
        model_checksum=model.checksum,
        dataset_id=model.dataset_id,
        algorithm=model.algorithm,
        algorithm_version=model.algorithm_version,
        config=model.config,
        filter=ViewFilterView(**view_filter.normalized()),
        complete=view.complete,
        counts=ViewCounts(
            model_events=model.events,
            model_cases=model.cases,
            total_activities=view.total_nodes,
            total_transitions=view.total_edges,
            visible_activities=len(view.nodes),
            visible_transitions=len(view.edges),
            hidden_activities=view.hidden_nodes,
            hidden_transitions=view.hidden_edges,
            hidden_transitions_below_threshold=view.hidden_edges_below_threshold,
            hidden_transitions_with_hidden_activity=view.hidden_edges_with_hidden_activity,
        ),
        budget=ViewBudget(
            max_activities=view.budget.max_activities,
            max_transitions=view.budget.max_transitions,
        ),
        activities=[
            ViewActivity(
                id=v.node.id,
                activity=v.node.activity,
                lifecycle=v.node.lifecycle,
                occurrences=v.node.occurrences,
                cases=v.node.cases,
                starts=v.node.starts,
                ends=v.node.ends,
                hidden_incoming=v.hidden_incoming,
                hidden_outgoing=v.hidden_outgoing,
            )
            for v in view.nodes
        ],
        transitions=[
            ViewTransition(
                id=e.id, source=e.source, target=e.target, occurrences=e.occurrences, cases=e.cases
            )
            for e in view.edges
        ],
    )


@router.get("/models/{model_id}/activities", summary="Activities, most frequent first")
async def list_activities(
    model_id: uuid.UUID,
    session: Session,
    cursor: Cursor = None,
    limit: Limit = 100,
    boundary: Annotated[
        Literal["start", "end"] | None,
        Query(description="Only activities that start (or end) at least one case."),
    ] = None,
) -> ActivityPage:
    scope = cursor_scope("model-activities/1", model_id, boundary)
    rows, next_rank = await service.list_activities(
        session, model_id, after_rank=_rank(cursor, scope), limit=limit, boundary=boundary
    )
    return ActivityPage(
        items=[ActivityView.of(row) for row in rows],
        next_cursor=encode_cursor([next_rank], scope=scope) if next_rank is not None else None,
    )


@router.get("/models/{model_id}/transitions", summary="Transitions, most frequent first")
async def list_transitions(
    model_id: uuid.UUID, session: Session, cursor: Cursor = None, limit: Limit = 100
) -> TransitionPage:
    scope = cursor_scope("model-transitions/1", model_id)
    rows, next_rank = await service.list_transitions(
        session, model_id, after_rank=_rank(cursor, scope), limit=limit
    )
    return TransitionPage(
        items=[_transition_view(edge, source, target) for edge, source, target in rows],
        next_cursor=encode_cursor([next_rank], scope=scope) if next_rank is not None else None,
    )


@router.get("/models/{model_id}/activities/{node_id}", summary="One activity of a model")
async def get_activity(model_id: uuid.UUID, node_id: uuid.UUID, session: Session) -> ActivityView:
    return ActivityView.of(await service.get_activity(session, model_id, node_id))


@router.get("/models/{model_id}/transitions/{edge_id}", summary="One transition of a model")
async def get_transition(
    model_id: uuid.UUID, edge_id: uuid.UUID, session: Session
) -> TransitionView:
    edge, source, target = await service.get_transition(session, model_id, edge_id)
    return _transition_view(edge, source, target)


@router.get(
    "/models/{model_id}/activities/{node_id}/cases",
    summary="Cases containing an activity, by case ID",
)
async def activity_cases(
    model_id: uuid.UUID,
    node_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> CaseCountPage:
    scope = cursor_scope("activity-cases/1", model_id, node_id)
    rows, after = await service.activity_cases(
        session, settings, model_id, node_id, after=_case(cursor, scope), limit=limit
    )
    return CaseCountPage(
        items=[CaseCountView(case_id=row.case_id, count=row.count) for row in rows],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


@router.get(
    "/models/{model_id}/activities/{node_id}/events",
    summary="Events counted for an activity, in canonical trace order",
)
async def activity_events(
    model_id: uuid.UUID,
    node_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> ProvenanceEventPage:
    scope = cursor_scope("activity-events/1", model_id, node_id)
    rows, after = await service.activity_events(
        session,
        settings,
        model_id,
        node_id,
        after=EventCursor.decode(cursor, scope) if cursor else None,
        limit=limit,
    )
    label = await _labels(session, settings, model_id)
    return ProvenanceEventPage(
        items=[ProvenanceEvent.of(row, label) for row in rows],
        next_cursor=after.encode(scope) if after else None,
    )


@router.get(
    "/models/{model_id}/transitions/{edge_id}/cases",
    summary="Cases containing a transition, by case ID",
)
async def transition_cases(
    model_id: uuid.UUID,
    edge_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> CaseCountPage:
    scope = cursor_scope("transition-cases/1", model_id, edge_id)
    rows, after = await service.transition_cases(
        session, settings, model_id, edge_id, after=_case(cursor, scope), limit=limit
    )
    return CaseCountPage(
        items=[CaseCountView(case_id=row.case_id, count=row.count) for row in rows],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


@router.get(
    "/models/{model_id}/transitions/{edge_id}/pairs",
    summary="Adjacent event pairs counted for a transition, in canonical trace order",
)
async def transition_pairs(
    model_id: uuid.UUID,
    edge_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> EventPairPage:
    scope = cursor_scope("transition-pairs/1", model_id, edge_id)
    rows, after = await service.transition_pairs(
        session,
        settings,
        model_id,
        edge_id,
        after=EventCursor.decode(cursor, scope) if cursor else None,
        limit=limit,
    )
    label = await _labels(session, settings, model_id)
    return EventPairPage(
        items=[EventPairView.of(row, label) for row in rows],
        next_cursor=after.encode(scope) if after else None,
    )
