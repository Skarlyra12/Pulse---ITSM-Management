"""HTTP routes of Process Analytics."""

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
from pulse.modules.analytics import service
from pulse.modules.analytics.engine import AnalyticsConfig, CompletionPolicy, LifecyclePolicy
from pulse.modules.analytics.engine.bottlenecks import DEFAULT_MIN_SAMPLES
from pulse.modules.analytics.jobs import AnalyticsQueue
from pulse.modules.analytics.models import AnalyticsStatus
from pulse.modules.analytics.schemas import (
    ActivityMetricItem,
    ActivityMetricPage,
    ActivityMetricView,
    AnalyticsJobView,
    AnalyticsRequest,
    AnalyticsResultSummary,
    AnalyticsResultView,
    BottleneckPage,
    CaseContributionPage,
    CaseContributionView,
    DistributionView,
    ElapsedPairPage,
    ElapsedPairView,
    ExecutionPage,
    ExecutionView,
    NodeMetricView,
    NodeRefView,
    OverlayActivity,
    OverlayTransition,
    OverlayView,
    RankedTransitionView,
    ReworkCasePage,
    ReworkCaseView,
    TransitionMetricPage,
    TransitionMetricView,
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

router = APIRouter(prefix="/api/v1", tags=["analytics"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Cursor = Annotated[str | None, Query(max_length=8192)]
Limit = Annotated[int, Query(ge=1, le=500)]

INTERPRETATION = (
    "Observed elapsed time between consecutive events of a case: where cases were seen to "
    "spend time. Not a cause: a long transition does not show which activity, team or "
    "decision delayed it."
)

_PLAIN_COUNT = re.compile(r"[1-9][0-9]{0,9}")


def _plain_count(value: object) -> object:
    """The graph view's threshold rule (ADR-0026, F-14)."""
    if isinstance(value, str) and not _PLAIN_COUNT.fullmatch(value):
        raise ValueError(
            "a threshold is written as plain decimal digits: no sign, space, separator, "
            "decimal point or leading zero"
        )
    return value


Threshold = Annotated[
    int,
    Query(
        ge=1,
        le=2**31 - 1,
        description="As for the graph view: an absolute count, written as plain decimal digits.",
    ),
    BeforeValidator(_plain_count),
]


def get_analytics_queue(request: Request) -> JobQueue:
    return AnalyticsQueue(request.app.state.celery)


Queue = Annotated[JobQueue, Depends(get_analytics_queue)]


def _node(ref: service.NodeRef) -> NodeRefView:
    return NodeRefView(id=ref.id, activity=ref.activity, lifecycle=ref.lifecycle)


def _transition(
    row: object, source: service.NodeRef, target: service.NodeRef
) -> TransitionMetricView:
    return TransitionMetricView(
        edge_id=row.edge_id,  # type: ignore[attr-defined]
        position=row.position,  # type: ignore[attr-defined]
        source=_node(source),
        target=_node(target),
        elapsed=DistributionView.of_transition(row),  # type: ignore[arg-type]
    )


def _int_key(cursor: str | None, scope: str) -> int | None:
    if cursor is None:
        return None
    (value,) = decode_cursor(cursor, 1, scope=scope)
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= INT32_MAX:
        raise InvalidCursorError("The cursor is not one this API issued.")
    return value


def _text_key(cursor: str | None, scope: str) -> str | None:
    if cursor is None:
        return None
    (value,) = decode_cursor(cursor, 1, scope=scope)
    if not isinstance(value, str):
        raise InvalidCursorError("The cursor is not one this API issued.")
    return value


async def _labels(session: AsyncSession, settings: Settings, result_id: uuid.UUID) -> ResourceLabel:
    """How the resources of a result's events are shown. A pseudonym depends on the dataset,
    which those rows do not carry, so it is read only when names are pseudonymised."""
    dataset_id = None
    if settings.resource_names is ResourceNames.PSEUDONYMISED:
        dataset_id = (await service.get_result(session, result_id)).dataset_id
    return resource_labels(settings, dataset_id)


# --- requests and results ------------------------------------------------------------------


@router.post(
    "/models/{model_id}/analytics",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Compute performance analytics for a process model",
    description=(
        "Returns the job for this model and configuration: a new one (202), one already "
        "pending or running (202), or the completed one whose result already exists (200). "
        "Identical requests never compute a result twice. Poll the job at `Location`."
    ),
    responses={
        status.HTTP_200_OK: {"model": AnalyticsJobView, "description": "Already computed."},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "An unknown activity, an unsupported model or too many events.",
        },
    },
)
async def request_analytics(
    model_id: uuid.UUID,
    body: AnalyticsRequest,
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
) -> AnalyticsJobView:
    config = AnalyticsConfig(
        CompletionPolicy(tuple(body.end_activities), tuple(body.start_activities)),
        LifecyclePolicy(body.resources),
    )
    job, created = await service.request_analytics(session, settings, queue, model_id, config)
    if not created and job.status == AnalyticsStatus.COMPLETED:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = f"{router.prefix}/analytics-jobs/{job.id}"
    return AnalyticsJobView.of(job)


@router.get("/analytics-jobs/{job_id}", summary="Analytics job status")
async def get_analytics_job(job_id: uuid.UUID, session: Session) -> AnalyticsJobView:
    return AnalyticsJobView.of(await service.get_job(session, job_id))


@router.get("/models/{model_id}/analytics", summary="Analytics results of a model, newest first")
async def list_results(model_id: uuid.UUID, session: Session) -> list[AnalyticsResultSummary]:
    return [AnalyticsResultSummary.of(row) for row in await service.list_results(session, model_id)]


@router.get(
    "/analytics/{result_id}",
    summary="An analytics result: identity, coverage, case throughput and spans",
)
async def get_result(result_id: uuid.UUID, session: Session) -> AnalyticsResultView:
    return AnalyticsResultView.of(await service.get_result(session, result_id))


@router.get(
    "/analytics/{result_id}/transitions",
    summary="Elapsed time per transition, in the model's canonical order",
)
async def list_transitions(
    result_id: uuid.UUID, session: Session, cursor: Cursor = None, limit: Limit = 100
) -> TransitionMetricPage:
    scope = cursor_scope("analytics-transitions/1", result_id)
    rows, after = await service.list_transitions(
        session, result_id, after_position=_int_key(cursor, scope), limit=limit
    )
    return TransitionMetricPage(
        items=[_transition(row, source, target) for row, source, target in rows],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


@router.get("/analytics/{result_id}/transitions/{edge_id}", summary="One transition's elapsed time")
async def get_transition(
    result_id: uuid.UUID, edge_id: uuid.UUID, session: Session
) -> TransitionMetricView:
    _result, row, source, target = await service.transition_metric(session, result_id, edge_id)
    return _transition(row, source, target)


@router.get(
    "/analytics/{result_id}/activities",
    summary="Executions, rework, processing and waiting time per activity, by name",
)
async def list_activities(
    result_id: uuid.UUID, session: Session, cursor: Cursor = None, limit: Limit = 100
) -> ActivityMetricPage:
    scope = cursor_scope("analytics-activities/1", result_id)
    rows, after = await service.list_activities(
        session, result_id, after_position=_int_key(cursor, scope), limit=limit
    )
    return ActivityMetricPage(
        items=[
            ActivityMetricItem(
                **ActivityMetricView.of(row).model_dump(), nodes=[_node(node) for node in nodes]
            )
            for row, nodes in rows
        ],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


@router.get(
    "/analytics/{result_id}/activities/{node_id}",
    summary="The metrics of a model node's activity",
)
async def get_activity(
    result_id: uuid.UUID, node_id: uuid.UUID, session: Session
) -> NodeMetricView:
    _result, node, row = await service.activity_metric(session, result_id, node_id)
    return NodeMetricView(**ActivityMetricView.of(row).model_dump(), node=_node(node))


@router.get(
    "/analytics/{result_id}/bottlenecks",
    summary="Transitions ranked by elapsed time: where cases were observed to wait",
    description=INTERPRETATION,
)
async def bottlenecks(
    result_id: uuid.UUID,
    session: Session,
    statistic: Annotated[
        Literal["median", "p90", "p95", "mean", "total"],
        Query(description="The ranking statistic of each transition's elapsed time."),
    ] = "median",
    min_samples: Annotated[
        int, Query(ge=1, le=2**31 - 1, description="Transitions with fewer pairs are left out.")
    ] = DEFAULT_MIN_SAMPLES,
    limit: Annotated[int, Query(ge=1, le=500)] = 20,
) -> BottleneckPage:
    page = await service.bottlenecks(
        session, result_id, statistic=statistic, min_samples=min_samples, limit=limit
    )
    return BottleneckPage(
        statistic=statistic,
        min_samples=min_samples,
        considered=page.considered,
        ranked=page.ranked,
        below_min_samples=page.below_min_samples,
        interpretation=INTERPRETATION,
        items=[
            RankedTransitionView(
                rank=item.rank,
                tied=item.tied,
                value_us=str(item.value),
                transition=_transition(item.metric, item.source, item.target),
            )
            for item in page.items
        ],
    )


@router.get(
    "/analytics/{result_id}/overlay",
    summary="Metrics of the elements of one graph view",
    description=(
        "The activities and transitions `GET /models/{id}/graph` shows for the same "
        "thresholds, with their metrics, and nothing else. A view too large to draw is "
        "refused the same way (`graph-view-too-large`)."
    ),
    responses={
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "Too large to draw (`graph-view-too-large`), or an invalid filter.",
        }
    },
)
async def overlay(
    result_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    min_activity_occurrences: Threshold = 1,
    min_transition_occurrences: Threshold = 1,
) -> OverlayView:
    found = await service.overlay(
        session, settings, result_id, min_activity_occurrences, min_transition_occurrences
    )
    return OverlayView(
        result_id=found.result.id,
        result_checksum=found.result.checksum,
        model_id=found.result.model_id,
        model_checksum=found.result.model_checksum,
        view_id=found.view.view_id,
        min_activity_occurrences=found.filter["min_activity_occurrences"],
        min_transition_occurrences=found.filter["min_transition_occurrences"],
        activities=[
            OverlayActivity(node=_node(node), metrics=ActivityMetricView.of(row))
            for node, row in found.activities
        ],
        transitions=[
            OverlayTransition(edge_id=row.edge_id, elapsed=DistributionView.of_transition(row))
            for row in found.transitions
        ],
    )


# --- provenance ----------------------------------------------------------------------------


@router.get(
    "/analytics/{result_id}/cases",
    summary="Per-case observations: boundary events, span, status and rework",
)
async def case_contributions(
    result_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    status_filter: Annotated[
        Literal["complete", "open", "missing_start", "undetermined"] | None,
        Query(alias="status", description="Only cases with this completeness status."),
    ] = None,
    rework: Annotated[bool, Query(description="Only cases with rework.")] = False,
    order: Annotated[
        Literal["case", "longest"], Query(description="By case ID, or longest span first.")
    ] = "case",
    cursor: Cursor = None,
    limit: Limit = 100,
) -> CaseContributionPage:
    scope = cursor_scope("analytics-cases/1", result_id, status_filter, rework, order)
    after = None
    if cursor is not None:
        after = decode_cursor(cursor, 2 if order == "longest" else 1, scope=scope)
        valid = (
            isinstance(after[0], int)
            and not isinstance(after[0], bool)
            and after[0] >= 0
            and isinstance(after[1], str)
            if order == "longest"
            else isinstance(after[0], str)
        )
        if not valid:
            raise InvalidCursorError("The cursor is not one this API issued.")
    rows, next_key = await service.case_contributions(
        session,
        result_id,
        status=status_filter,
        rework_only=rework,
        order=order,
        after=after,
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    # No dataset: the case rows hold no resource, so there is none to make a pseudonym of.
    label = resource_labels(settings, None)
    return CaseContributionPage(
        items=[CaseContributionView.of(row, label) for row in rows],
        next_cursor=encode_cursor(next_key, scope=scope) if next_key is not None else None,
    )


@router.get(
    "/analytics/{result_id}/activities/{node_id}/executions",
    summary="Paired executions and unpairable lifecycle events of an activity",
)
async def executions(
    result_id: uuid.UUID,
    node_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    status_filter: Annotated[
        Literal["paired", "missing_start", "missing_complete", "ambiguous"] | None,
        Query(alias="status"),
    ] = None,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> ExecutionPage:
    scope = cursor_scope("analytics-executions/1", result_id, node_id, status_filter)
    node, rows, after = await service.executions(
        session,
        result_id,
        node_id,
        status=status_filter,
        after_position=_int_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    label = await _labels(session, settings, result_id)
    return ExecutionPage(
        node=_node(node),
        items=[ExecutionView.of(row, label) for row in rows],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


@router.get(
    "/analytics/{result_id}/activities/{node_id}/rework",
    summary="Cases in which an activity was executed more than once",
)
async def rework_cases(
    result_id: uuid.UUID,
    node_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> ReworkCasePage:
    scope = cursor_scope("analytics-rework/1", result_id, node_id)
    node, rows, after = await service.rework_cases(
        session,
        result_id,
        node_id,
        after=_text_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return ReworkCasePage(
        node=_node(node),
        items=[ReworkCaseView.of(row) for row in rows],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


@router.get(
    "/analytics/{result_id}/transitions/{edge_id}/pairs",
    summary="The event pairs behind a transition's elapsed times, in canonical trace order",
)
async def transition_pairs(
    result_id: uuid.UUID,
    edge_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> ElapsedPairPage:
    scope = cursor_scope("analytics-pairs/1", result_id, edge_id)
    rows, after = await service.transition_pairs(
        session,
        settings,
        result_id,
        edge_id,
        after=EventCursor.decode(cursor, scope) if cursor else None,
        limit=limit,
    )
    label = await _labels(session, settings, result_id)
    return ElapsedPairPage(
        items=[ElapsedPairView.of(pair, elapsed, label) for pair, elapsed in rows],
        next_cursor=after.encode(scope) if after else None,
    )
