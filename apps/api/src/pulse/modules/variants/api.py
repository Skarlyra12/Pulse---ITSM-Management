"""HTTP routes of the variant explorer (grouping)."""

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
from pulse.modules.variants.jobs import VariantQueue
from pulse.modules.variants.models import VariantStatus
from pulse.modules.variants.schemas import Variant as VariantView
from pulse.modules.variants.schemas import (
    VariantActivity,
    VariantActivityPage,
    VariantCase,
    VariantCasePage,
    VariantGrouping,
    VariantGroupingPage,
    VariantGroupingSummary,
    VariantJob,
    VariantRankingPage,
    VariantStep,
    VariantStepPage,
)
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
    if not isinstance(value, str):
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
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def ranking(
    grouping_id: GroupingId,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: VariantLimit = 50,
) -> VariantRankingPage:
    scope = cursor_scope("variant-ranking/1", grouping_id)
    page = await service.ranking(
        session,
        grouping_id,
        after=_int_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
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
        "The events of a case come from `GET /datasets/{id}/events?case_id=`."
    ),
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_cases(
    grouping_id: GroupingId,
    session: Session,
    settings: AppSettings,
    which: Annotated[CaseParameters, Depends()],
    cursor: Cursor = None,
    limit: CaseLimit = 100,
) -> VariantCasePage:
    scope = cursor_scope(
        "variant-cases/1",
        grouping_id,
        which.variant,
        which.order_dependent,
        which.without_steps,
        which.with_other_events,
    )
    selection = service.CaseSelection(
        variant=which.variant,
        order_dependent=which.order_dependent,
        without_steps=which.without_steps,
        with_other_events=which.with_other_events,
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
