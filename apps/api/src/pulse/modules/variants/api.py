"""HTTP routes of the variant explorer (grouping, filters, comparisons, clusters)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.database import get_session
from pulse.dependencies import get_app_settings
from pulse.errors import ProblemDetail
from pulse.leasing import JobQueue
from pulse.modules.variants import service
from pulse.modules.variants.engine import canonical_json
from pulse.modules.variants.engine.filters import CaseFilter
from pulse.modules.variants.jobs import VariantQueue
from pulse.modules.variants.models import VariantJob as JobRow
from pulse.modules.variants.models import VariantStatus
from pulse.modules.variants.schemas import (
    CLUSTER_GUARANTEE_RULES,
    FILTER_RULES,
    MAX_NAMES,
    MAX_TIME_LENGTH,
    ActivityName,
    CaseOutcome,
    Change,
    LeftOutReason,
    Side,
    VariantActivity,
    VariantActivityPage,
    VariantCase,
    VariantCasePage,
    VariantClustering,
    VariantClusteringPage,
    VariantClusteringSummary,
    VariantClusterMember,
    VariantClusterMemberPage,
    VariantClusterPage,
    VariantComparison,
    VariantComparisonItem,
    VariantComparisonItemPage,
    VariantComparisonPage,
    VariantComparisonRequest,
    VariantComparisonSummary,
    VariantDifference,
    VariantExcludedPage,
    VariantGrouping,
    VariantGroupingPage,
    VariantGroupingSummary,
    VariantJob,
    VariantRankingPage,
    VariantStep,
    VariantStepPage,
)
from pulse.modules.variants.schemas import Variant as VariantView
from pulse.pagination import (
    INT32_MAX,
    InvalidCursorError,
    cursor_scope,
    decode_cursor,
    encode_cursor,
)

router = APIRouter(prefix="/api/v1", tags=["variants"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Cursor = Annotated[str | None, Query(max_length=8192)]
# A row of the ranking can carry 30 names of 4,096 characters: variant lists are shorter.
VariantLimit = Annotated[int, Query(ge=1, le=100)]
CaseLimit = Annotated[int, Query(ge=1, le=500)]
GroupingId = Annotated[uuid.UUID, Path()]
VariantNumber = Annotated[int, Path(ge=1, le=INT32_MAX, description="The number of a variant.")]

NOT_FOUND = {"model": ProblemDetail, "description": "No such resource."}
INVALID_FILTER = {
    "model": ProblemDetail,
    "description": "A filter that is refused (`invalid-case-filter`, `unknown-activity`). "
    + FILTER_RULES,
}
ComparisonId = Annotated[uuid.UUID, Path()]


@dataclass
class FilterParameters:
    """A filter in the address (ADR-0041). Write the `+` of an offset as `%2B`."""

    from_: Annotated[
        str | None,
        Query(
            alias="from",
            max_length=MAX_TIME_LENGTH,
            description="Cases that start at or after this time. Once. " + FILTER_RULES,
        ),
    ] = None
    to: Annotated[
        str | None,
        Query(max_length=MAX_TIME_LENGTH, description="Cases that start before this time. Once."),
    ] = None
    starts_with: Annotated[
        list[ActivityName] | None,
        Query(max_length=MAX_NAMES, description="The first step. Repeated, once per name."),
    ] = None
    ends_with: Annotated[
        list[ActivityName] | None,
        Query(max_length=MAX_NAMES, description="The last step. Repeated, once per name."),
    ] = None


def requested_filter(
    request: Request, given: Annotated[FilterParameters, Depends()]
) -> CaseFilter | None:
    """The filter of a request in its normalised form, or None when it gives no part of one."""
    if (given.from_, given.to, given.starts_with, given.ends_with) == (None, None, None, None):
        return None
    if any(len(request.query_params.getlist(name)) > 1 for name in ("from", "to")):
        raise service.InvalidFilterError("A period has one `from` and one `to`.")
    return service.parse_filter(
        {
            "period": {"from": given.from_, "to": given.to},
            "starts_with": given.starts_with,
            "ends_with": given.ends_with,
        }
    )


Filter = Annotated[CaseFilter | None, Depends(requested_filter)]


def _filter_key(case_filter: CaseFilter) -> str:
    """The part of a cursor's scope that belongs to a filter: its canonical form."""
    return canonical_json(case_filter.canonical()).decode()


@dataclass
class CaseParameters:
    """The query parameters that select cases. They combine with *and*."""

    variant: Annotated[int | None, Query(ge=1, le=INT32_MAX)] = None
    order_dependent: bool | None = None
    without_steps: bool | None = None
    with_other_events: bool | None = None


def get_variants_queue(request: Request) -> JobQueue:
    return VariantQueue(request.app.state.celery)


Queue = Annotated[JobQueue, Depends(get_variants_queue)]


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
    # A lone surrogate is valid JSON and cannot be encoded for the database.
    if not isinstance(value, str) or any("\ud800" <= character <= "\udfff" for character in value):
        raise InvalidCursorError("The cursor is not one this API issued.")
    return value


def _created_key(cursor: str | None, scope: str) -> tuple[datetime, uuid.UUID] | None:
    if cursor is None:
        return None
    created, last = decode_cursor(cursor, 2, scope=scope)
    try:
        moment = datetime.fromisoformat(created)
        if moment.tzinfo is None:
            raise ValueError  # a time without an offset is not one we issued
        # In UTC here, so that a date that only exists with its offset (year 1 at +14:00, year
        # 9999 at -14:00) is refused as a cursor and never reaches SQL.
        return moment.astimezone(UTC), uuid.UUID(last)
    except (ValueError, TypeError, AttributeError, OverflowError) as exc:
        raise InvalidCursorError("The cursor is not one this API issued.") from exc


def _member_key(cursor: str | None, scope: str) -> tuple[int, int] | None:
    """A cluster member's place: its distance, then its ranking position."""
    if cursor is None:
        return None
    key = decode_cursor(cursor, 2, scope=scope)
    for value in key:
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= INT32_MAX:
            raise InvalidCursorError("The cursor is not one this API issued.")
    return key[0], key[1]


# --- requests and jobs ---------------------------------------------------------------------


@router.post(
    "/datasets/{dataset_id}/variants",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Group a dataset's cases into variants",
    description=(
        "Returns the job for this dataset: a new one (202), one already pending or running "
        "(202), or the completed one whose grouping already exists (200). Identical requests "
        "never compute a grouping twice. There is one configuration, so there is no body. "
        "Poll the job at `Location`."
    ),
    responses={
        status.HTTP_200_OK: {"model": VariantJob, "description": "Already computed."},
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "Too many events (`dataset-too-large`).",
        },
    },
)
async def request_grouping(
    dataset_id: uuid.UUID,
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
) -> VariantJob:
    job, created = await service.request_grouping(session, settings, queue, dataset_id)
    return _accepted(response, job, created)


def _accepted(response: Response, job: JobRow, created: bool) -> VariantJob:
    """202, or 200 for a job whose result exists already, with the job's address."""
    if not created and job.status == VariantStatus.COMPLETED:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = f"{router.prefix}/variant-jobs/{job.id}"
    return VariantJob.of(job)


@router.get(
    "/variant-jobs/{job_id}",
    summary="Variant job status",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_variant_job(job_id: uuid.UUID, session: Session, settings: AppSettings) -> VariantJob:
    return VariantJob.of(await service.get_job(session, job_id, settings.provenance_timeout_ms))


# --- groupings -----------------------------------------------------------------------------


@router.get(
    "/datasets/{dataset_id}/variants",
    summary="A dataset's variant groupings, newest first",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_groupings(
    dataset_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantGroupingPage:
    scope = cursor_scope("variant-groupings/1", dataset_id)
    found, after = await service.list_groupings(
        session,
        dataset_id,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantGroupingPage(
        items=[VariantGroupingSummary.of(grouping) for grouping in found],
        next_cursor=encode_cursor([after[0].isoformat(), str(after[1])], scope=scope)
        if after is not None
        else None,
    )


@router.get(
    "/variant-groupings/{grouping_id}",
    summary="A variant grouping: identity, configuration, totals and checksum",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_grouping(
    grouping_id: GroupingId, session: Session, settings: AppSettings
) -> VariantGrouping:
    detail = await service.get_grouping(session, grouping_id, settings.provenance_timeout_ms)
    return VariantGrouping.detailed(detail)


@router.get(
    "/variant-groupings/{grouping_id}/activities",
    summary="Every activity of the log, with its steps and other events",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_activities(
    grouping_id: GroupingId,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: CaseLimit = 100,
) -> VariantActivityPage:
    scope = cursor_scope("variant-activities/1", grouping_id)
    found, after = await service.list_activities(
        session,
        grouping_id,
        after=_int_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantActivityPage(
        items=[VariantActivity.of(row) for row in found],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


# --- the ranking and one variant -----------------------------------------------------------


@router.get(
    "/variant-groupings/{grouping_id}/variants",
    summary="The ranking: variants by cases, most first",
    description=(
        "Without a filter, every case with a step. With `from`, `to`, `starts_with` or "
        "`ends_with`, only the selected cases count: they are ranked per request, and the "
        "answer repeats the normalised filter with the totals of all four outcomes."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: INVALID_FILTER,
    },
)
async def ranking(
    grouping_id: GroupingId,
    session: Session,
    settings: AppSettings,
    case_filter: Filter,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantRankingPage:
    extra = () if case_filter is None else (_filter_key(case_filter),)
    scope = cursor_scope("variant-ranking/1", grouping_id, *extra)
    page = await service.ranking(
        session,
        grouping_id,
        after=_int_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
        case_filter=case_filter,
    )
    next_cursor = (
        encode_cursor([page.next_position], scope=scope) if page.next_position is not None else None
    )
    return VariantRankingPage.of(page, next_cursor)


@router.get(
    "/variant-groupings/{grouping_id}/variants/{number}",
    summary="One variant, its counts and the activities that repeat in it",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_variant(
    grouping_id: GroupingId, number: VariantNumber, session: Session, settings: AppSettings
) -> VariantView:
    detail = await service.get_variant(session, grouping_id, number, settings.provenance_timeout_ms)
    return VariantView.of(detail)


@router.get(
    "/variant-groupings/{grouping_id}/variants/{number}/steps",
    summary="A variant's steps, in order",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def variant_steps(
    grouping_id: GroupingId,
    number: VariantNumber,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: CaseLimit = 100,
) -> VariantStepPage:
    scope = cursor_scope("variant-steps/1", grouping_id, number)
    found, after = await service.variant_steps(
        session,
        grouping_id,
        number,
        after=_int_key(cursor, scope) or 0,
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantStepPage(
        items=[VariantStep(number=step.number, activity=step.activity) for step in found],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


# --- cases ---------------------------------------------------------------------------------


@router.get(
    "/variant-groupings/{grouping_id}/cases",
    summary="The cases behind a number of a grouping, by case ID",
    description=(
        "The parameters combine with *and*. `variant` lists a variant's cases, "
        "`order_dependent` the cases whose steps of two activities share an instant, "
        "`without_steps` the cases that have no step, and `with_other_events` those with "
        "events that are not steps. Each count of the grouping equals the list behind it. "
        "With a filter (`from`, `to`, `starts_with`, `ends_with`) every case has its `outcome`, "
        "and `outcome` lists the cases of one; a filtered ranking's row is its variant's cases "
        "with `outcome=selected`. The events of a case come from "
        "`GET /datasets/{id}/events?case_id=`."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: INVALID_FILTER,
    },
)
async def list_cases(
    grouping_id: GroupingId,
    session: Session,
    settings: AppSettings,
    which: Annotated[CaseParameters, Depends()],
    case_filter: Filter,
    outcome: Annotated[CaseOutcome | None, Query(description="Needs a filter.")] = None,
    cursor: Cursor = None,
    limit: CaseLimit = 100,
) -> VariantCasePage:
    if outcome is not None and case_filter is None:
        raise service.InvalidFilterError("An outcome needs a filter.")
    extra = () if case_filter is None else (_filter_key(case_filter), outcome)
    scope = cursor_scope(
        "variant-cases/1",
        grouping_id,
        which.variant,
        which.order_dependent,
        which.without_steps,
        which.with_other_events,
        *extra,
    )
    selection = service.CaseSelection(
        variant=which.variant,
        order_dependent=which.order_dependent,
        without_steps=which.without_steps,
        with_other_events=which.with_other_events,
        filter=case_filter,
        outcome=outcome,
    )
    found, after = await service.list_cases(
        session,
        grouping_id,
        selection,
        after=_text_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantCasePage(
        items=[VariantCase.of(row) for row in found],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


# --- comparisons ---------------------------------------------------------------------------


@router.post(
    "/variant-groupings/{grouping_id}/comparisons",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Compare two filters over one grouping",
    description=(
        "Returns the job for these two filters: a new one (202), one already pending or "
        "running (202), or the completed one whose comparison already exists (200). Two "
        "spellings of one filter share one result. Poll the job at `Location`. " + FILTER_RULES
    ),
    responses={
        status.HTTP_200_OK: {"model": VariantJob, "description": "Already computed."},
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_409_CONFLICT: {
            "model": ProblemDetail,
            "description": "A grouping of a version this code does not read "
            "(`grouping-not-supported`): request the grouping again.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: INVALID_FILTER,
    },
)
async def request_comparison(
    grouping_id: GroupingId,
    body: VariantComparisonRequest,
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
) -> VariantJob:
    filter_a, filter_b = (
        service.parse_filter(given.model_dump(by_alias=True)) for given in (body.a, body.b)
    )
    job, created = await service.request_comparison(
        session, settings, queue, grouping_id, filter_a, filter_b
    )
    return _accepted(response, job, created)


@router.get(
    "/variant-groupings/{grouping_id}/comparisons",
    summary="A grouping's comparisons with both definitions, newest first",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_comparisons(
    grouping_id: GroupingId,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantComparisonPage:
    scope = cursor_scope("variant-comparisons/1", grouping_id)
    found, after = await service.list_comparisons(
        session,
        grouping_id,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantComparisonPage(
        items=[VariantComparisonSummary.of(row) for row in found],
        next_cursor=encode_cursor([after[0].isoformat(), str(after[1])], scope=scope)
        if after is not None
        else None,
    )


@router.get(
    "/variant-comparisons/{comparison_id}",
    summary="A comparison: definitions, totals, classes, limit, identity and checksum",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_comparison(
    comparison_id: ComparisonId, session: Session, settings: AppSettings
) -> VariantComparison:
    detail = await service.get_comparison(session, comparison_id, settings.provenance_timeout_ms)
    return VariantComparison.detailed(detail)


@router.get(
    "/variant-comparisons/{comparison_id}/variants",
    summary="The variants of a comparison, in display order",
    description=(
        "Every variant with a selected case on either side, largest difference in share first. "
        "`change` lists one class, and `unsure` the common variants that may be common through "
        "unrecorded order alone, or the others."
    ),
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_comparison_items(
    comparison_id: ComparisonId,
    session: Session,
    settings: AppSettings,
    change: Change | None = None,
    unsure: bool | None = None,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantComparisonItemPage:
    scope = cursor_scope("variant-comparison-items/1", comparison_id, change, unsure)
    found, after = await service.list_comparison_items(
        session,
        comparison_id,
        change=change,
        unsure=unsure,
        after=_int_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantComparisonItemPage(
        items=[VariantComparisonItem.of(row) for row in found],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


@router.get(
    "/variant-comparisons/{comparison_id}/cases",
    summary="The cases behind a number of a comparison, by case ID",
    description=(
        "`side` is `a` or `b` for the selected cases of one filter, `both`, `neither`, or an "
        "outcome of one filter, such as `borderline_a`. `variant` and `order_dependent` narrow "
        "it. Each count of the comparison equals the list behind it."
    ),
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_comparison_cases(
    comparison_id: ComparisonId,
    session: Session,
    settings: AppSettings,
    side: Side,
    variant: Annotated[int | None, Query(ge=1, le=INT32_MAX)] = None,
    order_dependent: bool | None = None,
    cursor: Cursor = None,
    limit: CaseLimit = 100,
) -> VariantCasePage:
    scope = cursor_scope(
        "variant-comparison-cases/1", comparison_id, side, variant, order_dependent
    )
    found, after = await service.list_comparison_cases(
        session,
        comparison_id,
        service.ComparisonCaseSelection(side, variant, order_dependent),
        after=_text_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantCasePage(
        items=[VariantCase.of(row) for row in found],
        next_cursor=encode_cursor([after], scope=scope) if after is not None else None,
    )


# --- clusters and differences (ADR-0042) ---------------------------------------------------

ClusteringId = Annotated[uuid.UUID, Path()]
MaxEdits = Annotated[
    int,
    Query(ge=1, le=3, description="The threshold: a member is at most this far from the first."),
]


@router.post(
    "/variant-groupings/{grouping_id}/clusterings",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Group near-identical variants of one grouping",
    description=(
        "Returns the job for this grouping and the configured budgets: a new one (202), one "
        "already pending or running (202), or the completed one whose clustering already "
        "exists (200). There is no body. Poll the job at `Location`. " + CLUSTER_GUARANTEE_RULES
    ),
    responses={
        status.HTTP_200_OK: {"model": VariantJob, "description": "Already computed."},
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_409_CONFLICT: {
            "model": ProblemDetail,
            "description": "A grouping of a version this code does not read "
            "(`grouping-not-supported`): request the grouping again.",
        },
    },
)
async def request_clustering(
    grouping_id: GroupingId,
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
) -> VariantJob:
    job, created = await service.request_clustering(session, settings, queue, grouping_id)
    return _accepted(response, job, created)


@router.get(
    "/variant-groupings/{grouping_id}/clusterings",
    summary="A grouping's clusterings, newest first",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_clusterings(
    grouping_id: GroupingId,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantClusteringPage:
    scope = cursor_scope("variant-clusterings/1", grouping_id)
    found, after = await service.list_clusterings(
        session,
        grouping_id,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantClusteringPage(
        items=[VariantClusteringSummary.of(row) for row in found],
        next_cursor=encode_cursor([after[0].isoformat(), str(after[1])], scope=scope)
        if after is not None
        else None,
    )


@router.get(
    "/variant-clusterings/{clustering_id}",
    summary="A clustering: budgets, scope, why there are no clusters, identity and checksum",
    description=CLUSTER_GUARANTEE_RULES,
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_clustering(
    clustering_id: ClusteringId, session: Session, settings: AppSettings
) -> VariantClustering:
    found = await service.get_clustering(session, clustering_id, settings.provenance_timeout_ms)
    return VariantClustering.detailed(found)


@router.get(
    "/variant-clusterings/{clustering_id}/clusters",
    summary="The groups at one threshold, by the ranking position of their first variant",
    description=CLUSTER_GUARANTEE_RULES,
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_clusters(
    clustering_id: ClusteringId,
    session: Session,
    settings: AppSettings,
    max_edits: MaxEdits = 1,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantClusterPage:
    scope = cursor_scope("variant-clusters/1", clustering_id, max_edits)
    page = await service.list_clusters(
        session,
        clustering_id,
        max_edits,
        after=_int_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    next_cursor = (
        encode_cursor([page.next_position], scope=scope) if page.next_position is not None else None
    )
    return VariantClusterPage.of(page, max_edits, next_cursor)


@router.get(
    "/variant-clusterings/{clustering_id}/members",
    summary="The variants of one group, by distance to its first variant, then position",
    description=(
        "`representative` is the number of the group's first variant, which is listed first, at "
        "distance 0. A variant that represents no group at this threshold has an empty list. "
        + CLUSTER_GUARANTEE_RULES
    ),
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_cluster_members(
    clustering_id: ClusteringId,
    session: Session,
    settings: AppSettings,
    representative: Annotated[int, Query(ge=1, le=INT32_MAX)],
    max_edits: MaxEdits = 1,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantClusterMemberPage:
    scope = cursor_scope("variant-cluster-members/1", clustering_id, max_edits, representative)
    found, after = await service.list_cluster_members(
        session,
        clustering_id,
        max_edits,
        representative,
        after=_member_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantClusterMemberPage(
        items=[VariantClusterMember.of(row) for row in found],
        next_cursor=encode_cursor(list(after), scope=scope) if after is not None else None,
    )


@router.get(
    "/variant-clusterings/{clustering_id}/excluded",
    summary="The variants that a clustering left out for one reason",
    description=(
        "`too_long`: more steps than `max_steps`. `too_rare`: fewer cases than `min_cases`. "
        "`alone`: the one variant that was left when there are no clusters."
    ),
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_left_out(
    clustering_id: ClusteringId,
    session: Session,
    settings: AppSettings,
    reason: LeftOutReason,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantExcludedPage:
    scope = cursor_scope("variant-cluster-excluded/1", clustering_id, reason)
    found, after = await service.list_left_out(
        session,
        clustering_id,
        reason,
        after=_int_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantExcludedPage.of(
        found, encode_cursor([after], scope=scope) if after is not None else None
    )


@router.get(
    "/variant-groupings/{grouping_id}/variants/{number}/difference",
    summary="The changes that turn one variant into another",
    description=(
        "From the variant `from` to the variant `{number}`: one shortest list of steps kept, "
        "replaced, removed and added, always the same one. Computed on request and refused, "
        "before it is computed, if either variant has more steps than the clustering budget."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "Too many steps (`difference-too-long`).",
        },
    },
)
async def get_difference(
    grouping_id: GroupingId,
    number: VariantNumber,
    session: Session,
    settings: AppSettings,
    source: Annotated[
        int, Query(alias="from", ge=1, le=INT32_MAX, description="The number of a variant.")
    ],
) -> VariantDifference:
    found = await service.variant_difference(
        session,
        grouping_id,
        source,
        number,
        max_steps=settings.variants_cluster_max_steps,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return VariantDifference.of(found)
