"""HTTP routes of Process Discovery."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.database import get_session
from pulse.dependencies import get_app_settings
from pulse.leasing import JobQueue
from pulse.modules.discovery import service
from pulse.modules.discovery.engine import DiscoveryConfig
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
    ProcessModelSummary,
    ProcessModelView,
    ProvenanceEvent,
    ProvenanceEventPage,
    TransitionPage,
    TransitionView,
)
from pulse.modules.event_logs.service import EventCursor
from pulse.pagination import InvalidCursorError, cursor_scope, decode_cursor, encode_cursor

router = APIRouter(prefix="/api/v1", tags=["discovery"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Cursor = Annotated[str | None, Query(max_length=8192)]
Limit = Annotated[int, Query(ge=1, le=500)]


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
    if not isinstance(rank, int) or isinstance(rank, bool) or rank < 0:
        raise InvalidCursorError("The cursor is not one this API issued.")
    return rank


def _case(cursor: str | None, scope: str) -> str | None:
    if cursor is None:
        return None
    (case_id,) = decode_cursor(cursor, 1, scope=scope)
    if not isinstance(case_id, str):
        raise InvalidCursorError("The cursor is not one this API issued.")
    return case_id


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
    return ProvenanceEventPage(
        items=[ProvenanceEvent.of(row) for row in rows],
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
    return EventPairPage(
        items=[EventPairView.of(row) for row in rows],
        next_cursor=after.encode(scope) if after else None,
    )
