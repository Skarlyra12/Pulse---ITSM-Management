"""HTTP routes of organisational analyses, SLA rules and SLA evaluations (ADR-0050).

The four writes, the two requests, the import of a rule and its deletion, are refused in demo mode
and from another site by the single write guard (ADR-0013), before anything of the request is
read. A resource is addressed by its number in a result: no name stands in a path, a query or a
cursor.
"""

import uuid
from collections.abc import Callable
from dataclasses import asdict, astuple, dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from pydantic import BaseModel, StringConstraints, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.database import get_session
from pulse.dependencies import get_app_settings
from pulse.errors import ProblemDetail
from pulse.leasing import JobQueue
from pulse.modules.organization import service
from pulse.modules.organization.jobs import OrganizationQueue
from pulse.modules.organization.schemas import (
    Applies,
    Handover,
    HandoverPage,
    OrganizationCase,
    OrganizationCasePage,
    OrganizationJob,
    OrganizationPair,
    OrganizationPairPage,
    OrganizationResource,
    OrganizationResourcePage,
    OrganizationResult,
    OrganizationResultPage,
    OrganizationResultSummary,
    PairClass,
    ReturnFilter,
    SlaCase,
    SlaCasePage,
    SlaRequest,
    SlaResult,
    SlaResultPage,
    SlaResultSummary,
    SlaRule,
    SlaRulePage,
    SlaRuleProblem,
    SlaRuleSummary,
    Verdict,
    VerdictDetail,
    fitting,
)
from pulse.pagination import (
    INT32_MAX,
    InvalidCursorError,
    cursor_scope,
    decode_cursor,
    encode_cursor,
)
from pulse.pseudonyms import resource_labels

router = APIRouter(prefix="/api/v1", tags=["organization"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Cursor = Annotated[str | None, Query(max_length=8192)]
# A cursor of a list by case ID holds one: at most 4,096 characters, escaped and encoded.
CaseCursor = Annotated[str | None, Query(max_length=70_000)]
DatasetId = Annotated[uuid.UUID, Path()]
JobId = Annotated[uuid.UUID, Path()]
ResultId = Annotated[uuid.UUID, Path()]
RuleId = Annotated[uuid.UUID, Path()]
SummaryLimit = Annotated[int, Query(ge=1, le=100)]
PairLimit = Annotated[int, Query(ge=1, le=100)]
RowLimit = Annotated[int, Query(ge=1, le=500)]
ResourceNumber = Annotated[
    int | None, Query(ge=1, le=INT32_MAX, description="The number of a resource of this result.")
]
# A case ID, as the events of a case take it: the database holds no NUL.
LogText = Annotated[str, StringConstraints(max_length=4096, pattern=r"^[^\x00]*$")]

# What a part of a sort key can be: a ``bigint`` or an ``integer`` column up to its largest
# value, or a text.
_INT64_MAX = 2**63 - 1
_TEXT = None


def get_organization_queue(request: Request) -> JobQueue:
    return OrganizationQueue(request.app.state.celery)


Queue = Annotated[JobQueue, Depends(get_organization_queue)]

NOT_FOUND = {"model": ProblemDetail, "description": "No such resource."}
TOO_LARGE = {
    "model": ProblemDetail,
    "description": "A dataset over the event limit (`dataset-too-large`).",
}
UNKNOWN_RESOURCE = {
    "model": ProblemDetail,
    "description": "A resource number that the result does not have (`unknown-resource`).",
}


# --- cursors and pages ------------------------------------------------------------------------


def _fits(value: object, largest: int | None) -> bool:
    """Whether one part of a sort key fits its column: a whole number up to ``largest``, or,
    where that is ``_TEXT``, a text that can be sent to the database (a lone surrogate is valid
    JSON and cannot be encoded for it)."""
    if largest is _TEXT:
        return isinstance(value, str) and not any("\ud800" <= char <= "\udfff" for char in value)
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= largest


def _key(cursor: str | None, scope: str, columns: tuple[int | None, ...]) -> list[Any] | None:
    """The sort key of a cursor, checked part by part."""
    if cursor is None:
        return None
    key = decode_cursor(cursor, len(columns), scope=scope)
    if not all(_fits(value, largest) for value, largest in zip(key, columns, strict=True)):
        raise InvalidCursorError("The cursor is not one this API issued.")
    return key


def _created_key(cursor: str | None, scope: str) -> tuple[datetime, uuid.UUID] | None:
    if cursor is None:
        return None
    created, last = decode_cursor(cursor, 2, scope=scope)
    try:
        moment = datetime.fromisoformat(created)
        if moment.tzinfo is None:
            raise ValueError  # a time without an offset is not one we issued
        return moment.astimezone(UTC), uuid.UUID(last)
    except (ValueError, TypeError, AttributeError, OverflowError) as exc:
        raise InvalidCursorError("The cursor is not one this API issued.") from exc


def _created_cursor(created_at: datetime, row_id: uuid.UUID, scope: str) -> str:
    return encode_cursor([created_at.isoformat(), str(row_id)], scope=scope)


def _page[Row, Item: BaseModel](
    listing: service.Listing[Row],
    build: Callable[[Row], Item],
    key_of: Callable[[Row], list[Any]],
    scope: str,
) -> tuple[list[Item], str | None]:
    """The rows of a list behind a result as one answer of bounded size, and the cursor that
    continues after the last row that fitted."""
    items = [build(row) for row in listing.rows]
    if not items:
        return [], None

    def cursor_of(count: int) -> str:
        return encode_cursor(key_of(listing.rows[count - 1]), scope=scope)

    kept = fitting(items, cursor_of)
    more = listing.more or kept < len(items)
    return items[:kept], cursor_of(kept) if more else None


# --- organisational analyses ------------------------------------------------------------------


@router.post(
    "/datasets/{dataset_id}/organization",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request the organisational analysis of a dataset",
    description=(
        "Returns the job that computes the analysis, shared by identical requests. When the "
        "result is stored already, the answer is 200 with the completed job that computed it."
    ),
    responses={
        status.HTTP_200_OK: {"model": OrganizationJob, "description": "The result is stored."},
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: TOO_LARGE,
    },
)
async def request_organization_analysis(
    dataset_id: DatasetId,
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
) -> OrganizationJob:
    job, _ = await service.request_analysis(session, settings, queue, dataset_id)
    if service.outcome_id_of(job) is not None:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = f"{router.prefix}/organization-jobs/{job.id}"
    return OrganizationJob.of(job)


@router.get(
    "/datasets/{dataset_id}/organization",
    summary="The organisational analyses of a dataset, newest first",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_dataset_organization_results(
    dataset_id: DatasetId,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: SummaryLimit = 50,
) -> OrganizationResultPage:
    scope = cursor_scope("organization-results-of-dataset/1", dataset_id)
    found, more = await service.list_analyses_of_dataset(
        session,
        dataset_id,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return OrganizationResultPage(
        items=[OrganizationResultSummary.of(result) for result in found],
        next_cursor=_created_cursor(found[-1].created_at, found[-1].id, scope) if more else None,
    )


@router.get(
    "/organization-jobs/{job_id}",
    summary="A job of either computation: its status, and its result once completed",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_organization_job(
    job_id: JobId, session: Session, settings: AppSettings
) -> OrganizationJob:
    return OrganizationJob.of(
        await service.get_job(session, job_id, settings.provenance_timeout_ms)
    )


@router.get(
    "/organization-results/{result_id}",
    summary="An organisational analysis: every total, with its identity",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_organization_result(
    result_id: ResultId, session: Session, settings: AppSettings
) -> OrganizationResult:
    return OrganizationResult.detailed(
        await service.get_analysis(session, result_id, settings.provenance_timeout_ms)
    )


@router.get(
    "/organization-results/{result_id}/resources",
    summary="The resources of an analysis, most steps first",
    description=(
        "Recorded steps and cases of each resource: no measure of productivity, utilisation or "
        "individual performance. `number` keeps exactly that resource: one row, or none. A page "
        "also ends before the row that would take it above 1,048,576 bytes."
    ),
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_organization_resources(
    result_id: ResultId,
    session: Session,
    settings: AppSettings,
    number: ResourceNumber = None,
    cursor: Cursor = None,
    limit: RowLimit = 100,
) -> OrganizationResourcePage:
    scope = cursor_scope("organization-resources/1", result_id, number)
    key = _key(cursor, scope, (_INT64_MAX, INT32_MAX))
    listing = await service.list_resources(
        session,
        result_id,
        number=number,
        after=None if key is None else (key[0], key[1]),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    labels = resource_labels(settings, listing.dataset_id)
    items, after = _page(
        listing,
        lambda row: OrganizationResource.of(row, labels),
        lambda row: [row.steps, row.number],
        scope,
    )
    return OrganizationResourcePage(items=items, next_cursor=after)


@dataclass
class PairParameters:
    """The query parameters that narrow the pairs. They combine with *and*."""

    resource: ResourceNumber = None
    handovers: Annotated[
        bool | None, Query(description="`true` keeps the pairs with a handover.")
    ] = None


@router.get(
    "/organization-results/{result_id}/pairs",
    summary="The pairs of resources with a common case, most handovers first",
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: UNKNOWN_RESOURCE,
    },
)
async def list_organization_pairs(
    result_id: ResultId,
    session: Session,
    settings: AppSettings,
    which: Annotated[PairParameters, Depends()],
    cursor: Cursor = None,
    limit: PairLimit = 50,
) -> OrganizationPairPage:
    scope = cursor_scope("organization-pairs/1", result_id, *astuple(which))
    key = _key(cursor, scope, (_INT64_MAX, INT32_MAX, INT32_MAX, INT32_MAX))
    listing = await service.list_pairs(
        session,
        result_id,
        service.PairSelection(**asdict(which)),
        after=None if key is None else (key[0], key[1], key[2], key[3]),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    labels = resource_labels(settings, listing.dataset_id)
    items, after = _page(
        listing,
        lambda row: OrganizationPair.of(row, labels, listing.names),
        lambda row: [row.handovers, row.cases, row.a, row.b],
        scope,
    )
    return OrganizationPairPage(items=items, next_cursor=after)


@dataclass
class CaseParameters:
    """The query parameters that narrow the cases. They combine with *and*."""

    case_id: Annotated[
        LogText | None, Query(description="Exactly this case: one row, or none.")
    ] = None
    returns: ReturnFilter | None = None
    resource: ResourceNumber = None
    with_resource: Annotated[
        int | None,
        Query(
            alias="with",
            ge=1,
            le=INT32_MAX,
            description="A second resource of the case. Only with `resource`.",
        ),
    ] = None
    returned_to: ResourceNumber = None
    may_return_to: ResourceNumber = None
    pair_class: Annotated[
        PairClass | None,
        Query(description="The cases with at least one neighbouring pair of this class."),
    ] = None
    unattributed_step: Annotated[
        bool | None, Query(description="`true` keeps the cases with a step without a resource.")
    ] = None
    other_events: Annotated[
        bool | None, Query(description="`true` keeps the cases with an event that is not a step.")
    ] = None


@router.get(
    "/organization-results/{result_id}/cases",
    summary="The cases behind a number of an analysis, by case ID",
    description=(
        "The parameters combine with *and*. `returns=without_steps` lists the cases without a "
        "completed activity. Each count of cases of the result equals the list behind it. The "
        "events of a case come from `GET /datasets/{id}/events?case_id=`."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "`with` without `resource` (`invalid-organization-request`), or a "
            "resource number that the result does not have (`unknown-resource`).",
        },
    },
)
async def list_organization_cases(
    result_id: ResultId,
    session: Session,
    settings: AppSettings,
    which: Annotated[CaseParameters, Depends()],
    cursor: CaseCursor = None,
    limit: RowLimit = 100,
) -> OrganizationCasePage:
    scope = cursor_scope("organization-cases/1", result_id, *astuple(which))
    key = _key(cursor, scope, (_TEXT,))
    listing = await service.list_cases(
        session,
        result_id,
        service.CaseSelection(**asdict(which)),
        after=None if key is None else key[0],
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    labels = resource_labels(settings, listing.dataset_id)
    items, after = _page(
        listing,
        lambda row: OrganizationCase.of(row, labels, listing.names),
        lambda row: [row.case_id],
        scope,
    )
    return OrganizationCasePage(items=items, next_cursor=after)


@dataclass
class HandoverParameters:
    """Exactly one of four narrowings: a case, a pair in one direction, a giver or a receiver."""

    case_id: LogText | None = None
    from_number: Annotated[
        int | None,
        Query(alias="from", ge=1, le=INT32_MAX, description="The resource that gives."),
    ] = None
    to: Annotated[
        int | None, Query(ge=1, le=INT32_MAX, description="The resource that receives.")
    ] = None


@router.get(
    "/organization-results/{result_id}/handovers",
    summary="Handovers of a case, of a pair, or that a resource gives or receives",
    description=(
        "Exactly one of `case_id` (by place), `from` with `to` (by case ID and place), `from` "
        "(by receiver, case ID and place) or `to` (by case ID and place)."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "Not exactly one narrowing (`invalid-organization-request`), or a "
            "resource number that the result does not have (`unknown-resource`).",
        },
    },
)
async def list_organization_handovers(
    result_id: ResultId,
    session: Session,
    settings: AppSettings,
    which: Annotated[HandoverParameters, Depends()],
    cursor: CaseCursor = None,
    limit: RowLimit = 100,
) -> HandoverPage:
    selection = service.HandoverSelection(
        case_id=which.case_id, from_number=which.from_number, to_number=which.to
    )
    scope = cursor_scope("organization-handovers/1", result_id, *astuple(which))
    if which.case_id is not None:
        columns: tuple[int | None, ...] = (INT32_MAX,)
    elif which.from_number is not None and which.to is None:
        columns = (INT32_MAX, _TEXT, INT32_MAX)
    else:
        columns = (_TEXT, INT32_MAX)
    listing = await service.list_handovers(
        session,
        result_id,
        selection,
        after=_key(cursor, scope, columns),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    labels = resource_labels(settings, listing.dataset_id)
    items, after = _page(
        listing,
        lambda row: Handover.of(row, labels, listing.names),
        lambda row: service.handover_key(selection, row),
        scope,
    )
    return HandoverPage(items=items, next_cursor=after)


# --- SLA rules --------------------------------------------------------------------------------

# The body is read as bytes, not parsed by the framework: what a document may be is the engine's
# to say, rule by rule, and the checksum of what was sent needs the bytes.
RULE_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "description": "The rule document (ADR-0049): `format`, `version`, `name`, "
        "`applies_to`, `start`, `end` and `within_seconds`.",
        "content": {
            "application/json": {"schema": {"type": "object", "additionalProperties": True}}
        },
    }
}


@router.post(
    "/sla-rules",
    status_code=status.HTTP_201_CREATED,
    summary="Import an SLA rule",
    description=(
        "Reads a rule document and stores its rule. The same content is the same rule: it is "
        "answered with 200 and the stored rule, under the name it was first given."
    ),
    openapi_extra=RULE_BODY,
    responses={
        status.HTTP_200_OK: {"model": SlaRule, "description": "Already stored."},
        status.HTTP_413_CONTENT_TOO_LARGE: {
            "model": ProblemDetail,
            "description": "A body over the byte limit (`body-too-large`), refused unread.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": SlaRuleProblem,
            "description": "A document that is refused (`sla-rule-not-valid`).",
        },
    },
)
async def import_sla_rule(
    request: Request, response: Response, session: Session, settings: AppSettings
) -> SlaRule:
    detail, created = await service.import_rule(session, settings, await request.body())
    if not created:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = f"{router.prefix}/sla-rules/{detail.rule.id}"
    return SlaRule.detailed(detail)


@router.get("/sla-rules", summary="The SLA rules, newest first")
async def list_sla_rules(
    session: Session, settings: AppSettings, cursor: Cursor = None, limit: SummaryLimit = 50
) -> SlaRulePage:
    scope = cursor_scope("sla-rules/1")
    found, more = await service.list_rules(
        session,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return SlaRulePage(
        items=[SlaRuleSummary.of(rule) for rule in found],
        next_cursor=_created_cursor(found[-1].created_at, found[-1].id, scope) if more else None,
    )


@router.get(
    "/sla-rules/{rule_id}",
    summary="An SLA rule: what it says, its identity and what names it",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_sla_rule(rule_id: RuleId, session: Session, settings: AppSettings) -> SlaRule:
    return SlaRule.detailed(
        await service.get_rule(session, rule_id, settings.provenance_timeout_ms)
    )


@router.delete(
    "/sla-rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an SLA rule that nothing names",
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_409_CONFLICT: {
            "model": ProblemDetail,
            "description": "A result or a live job names the rule (`sla-rule-in-use`), with the "
            "counts `results` and `live_jobs`.",
        },
    },
)
async def delete_sla_rule(rule_id: RuleId, session: Session, settings: AppSettings) -> Response:
    await service.delete_rule(session, rule_id, settings.provenance_timeout_ms)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- SLA evaluations --------------------------------------------------------------------------

# Read as bytes too, so that a body that is not the request has this module's own problem code.
SLA_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": SlaRequest.model_json_schema()}},
    }
}


def _sla_request(body: bytes) -> SlaRequest:
    try:
        return SlaRequest.model_validate_json(body)
    except ValidationError:
        # The message names the rule, never what was submitted.
        raise service.InvalidSlaRequestError(
            'The body must be a JSON object {"rule_id": "<uuid>"} with no other member.'
        ) from None


@router.post(
    "/datasets/{dataset_id}/sla",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request the evaluation of a dataset under an SLA rule",
    description=(
        "Returns the job that computes the evaluation, shared by identical requests. When the "
        "result is stored already, the answer is 200 with the completed job that computed it."
    ),
    openapi_extra=SLA_BODY,
    responses={
        status.HTTP_200_OK: {"model": OrganizationJob, "description": "The result is stored."},
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "A body that is not the request (`invalid-sla-request`), or a dataset "
            "over the event limit (`dataset-too-large`).",
        },
    },
)
async def request_sla_evaluation(
    dataset_id: DatasetId,
    request: Request,
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
) -> OrganizationJob:
    body = _sla_request(await request.body())
    job, _ = await service.request_evaluation(session, settings, queue, dataset_id, body.rule_id)
    if service.outcome_id_of(job) is not None:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = f"{router.prefix}/organization-jobs/{job.id}"
    return OrganizationJob.of(job)


@router.get(
    "/datasets/{dataset_id}/sla",
    summary="The SLA evaluations of a dataset, newest first",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_dataset_sla_results(
    dataset_id: DatasetId,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: SummaryLimit = 50,
) -> SlaResultPage:
    scope = cursor_scope("sla-results-of-dataset/1", dataset_id)
    found, more = await service.list_evaluations_of_dataset(
        session,
        dataset_id,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return SlaResultPage(
        items=[SlaResultSummary.of(stored) for stored in found],
        next_cursor=_created_cursor(found[-1].result.created_at, found[-1].result.id, scope)
        if more
        else None,
    )


@router.get(
    "/sla-results/{result_id}",
    summary="An SLA evaluation: every total, with its identity",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_sla_result(result_id: ResultId, session: Session, settings: AppSettings) -> SlaResult:
    return SlaResult.detailed(
        await service.get_evaluation(session, result_id, settings.provenance_timeout_ms)
    )


@dataclass
class SlaCaseParameters:
    """The query parameters that narrow the cases of an evaluation. They combine with *and*."""

    case_id: Annotated[
        LogText | None, Query(description="Exactly this case: one row, or none.")
    ] = None
    verdict: Verdict | None = None
    detail: VerdictDetail | None = None
    applies: Annotated[
        Applies | None,
        Query(
            description="`yes`: met, breached, open or undetermined for an order. `no`: not "
            "applicable. `not_recorded`: undetermined for the attribute."
        ),
    ] = None
    attribute_changed: bool | None = None


@router.get(
    "/sla-results/{result_id}/cases",
    summary="The cases behind a number of an SLA evaluation, by case ID",
    description=(
        "The parameters combine with *and*. Each count of cases of the result equals the list "
        "behind it. The events of a case come from `GET /datasets/{id}/events?case_id=`."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "Parameters that cannot be combined (`invalid-sla-request`).",
        },
    },
)
async def list_sla_result_cases(
    result_id: ResultId,
    session: Session,
    settings: AppSettings,
    which: Annotated[SlaCaseParameters, Depends()],
    cursor: CaseCursor = None,
    limit: RowLimit = 100,
) -> SlaCasePage:
    scope = cursor_scope("sla-cases/1", result_id, *astuple(which))
    key = _key(cursor, scope, (_TEXT,))
    listing = await service.list_sla_cases(
        session,
        result_id,
        service.SlaCaseSelection(**asdict(which)),
        after=None if key is None else key[0],
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    items, after = _page(listing, SlaCase.of, lambda row: [row.case_id], scope)
    return SlaCasePage(items=items, next_cursor=after)
