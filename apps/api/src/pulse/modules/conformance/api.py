"""HTTP routes of conformance checking: reference models (ADR-0044), check jobs and results
(ADR-0046).

The three writes, the import, the deletion and the request of a check, are refused in demo mode and
from another site by the single write guard (ADR-0013), before anything of the request is read.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.database import get_session
from pulse.dependencies import get_app_settings
from pulse.errors import ProblemDetail
from pulse.leasing import JobQueue
from pulse.modules.conformance import service
from pulse.modules.conformance.jobs import ConformanceQueue
from pulse.modules.conformance.schemas import (
    CheckRequest,
    ConformanceJob,
    ConformanceResult,
    ConformanceResultPage,
    ConformanceResultSummary,
    ReferenceModel,
    ReferenceModelPage,
    ReferenceModelProblem,
    ReferenceModelSummary,
)
from pulse.pagination import InvalidCursorError, cursor_scope, decode_cursor, encode_cursor

router = APIRouter(prefix="/api/v1", tags=["conformance"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Cursor = Annotated[str | None, Query(max_length=8192)]
ModelLimit = Annotated[int, Query(ge=1, le=100)]
ModelId = Annotated[uuid.UUID, Path()]
DatasetId = Annotated[uuid.UUID, Path()]
JobId = Annotated[uuid.UUID, Path()]
ResultId = Annotated[uuid.UUID, Path()]
ResultLimit = Annotated[int, Query(ge=1, le=100)]


def get_conformance_queue(request: Request) -> JobQueue:
    return ConformanceQueue(request.app.state.celery)


Queue = Annotated[JobQueue, Depends(get_conformance_queue)]

NOT_FOUND = {"model": ProblemDetail, "description": "No such resource."}

# The body is read as bytes, not parsed by the framework: what a document may be is the engine's
# to say, rule by rule, and the checksum of what was sent needs the bytes.
DOCUMENT_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "description": "The model document (ADR-0044): `format`, `version`, `name` and `model`.",
        "content": {
            "application/json": {"schema": {"type": "object", "additionalProperties": True}}
        },
    }
}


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


@router.post(
    "/reference-models",
    status_code=status.HTTP_201_CREATED,
    summary="Import a reference model",
    description=(
        "Reads a model document and stores its model. The same content is the same model: it is "
        "answered with 200 and the stored model, under the name it was first given."
    ),
    openapi_extra=DOCUMENT_BODY,
    responses={
        status.HTTP_200_OK: {"model": ReferenceModel, "description": "Already stored."},
        status.HTTP_413_CONTENT_TOO_LARGE: {
            "model": ProblemDetail,
            "description": "A body over the byte limit (`body-too-large`), refused unread.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ReferenceModelProblem,
            "description": "A document that is refused (`reference-model-not-valid`).",
        },
    },
)
async def import_reference_model(
    request: Request, response: Response, session: Session, settings: AppSettings
) -> ReferenceModel:
    detail, created = await service.import_model(session, settings, await request.body())
    if not created:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = f"{router.prefix}/reference-models/{detail.model.id}"
    return ReferenceModel.detailed(detail)


@router.get("/reference-models", summary="The reference models, newest first")
async def list_reference_models(
    session: Session, settings: AppSettings, cursor: Cursor = None, limit: ModelLimit = 50
) -> ReferenceModelPage:
    scope = cursor_scope("reference-models/1")
    found, after = await service.list_models(
        session,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return ReferenceModelPage(
        items=[ReferenceModelSummary.of(model) for model in found],
        next_cursor=encode_cursor([after[0].isoformat(), str(after[1])], scope=scope)
        if after is not None
        else None,
    )


@router.get(
    "/reference-models/{model_id}",
    summary="A reference model: its blocks, counts, identity and what names it",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_reference_model(
    model_id: ModelId, session: Session, settings: AppSettings
) -> ReferenceModel:
    detail = await service.get_model(session, model_id, settings.provenance_timeout_ms)
    return ReferenceModel.detailed(detail)


@router.delete(
    "/reference-models/{model_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a reference model that nothing names",
    responses={
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_409_CONFLICT: {
            "model": ProblemDetail,
            "description": "A result or a live job names the model (`reference-model-in-use`), "
            "with the counts `results` and `live_jobs`.",
        },
    },
)
async def delete_reference_model(
    model_id: ModelId, session: Session, settings: AppSettings
) -> Response:
    await service.delete_model(session, model_id, settings.provenance_timeout_ms)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- checks ----------------------------------------------------------------------------------

# Read as bytes too, so that a body that is not the request has this module's own problem code.
CHECK_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": CheckRequest.model_json_schema()}},
    }
}


def _check_request(body: bytes) -> CheckRequest:
    try:
        return CheckRequest.model_validate_json(body)
    except ValidationError:
        # The message names the rule, never what was submitted.
        raise service.InvalidConformanceRequestError(
            'The body must be a JSON object {"model_id": "<uuid>"} with no other member.'
        ) from None


@router.post(
    "/datasets/{dataset_id}/conformance",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a check of a dataset against a reference model",
    description=(
        "Returns the job that computes the check, shared by identical requests. When the result "
        "is stored already, the answer is 200 with the completed job that computed it."
    ),
    openapi_extra=CHECK_BODY,
    responses={
        status.HTTP_200_OK: {"model": ConformanceJob, "description": "The result is stored."},
        status.HTTP_404_NOT_FOUND: NOT_FOUND,
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ProblemDetail,
            "description": "A body that is not the request (`invalid-conformance-request`), or "
            "a dataset over the event limit (`dataset-too-large`).",
        },
    },
)
async def request_conformance_check(
    dataset_id: DatasetId,
    request: Request,
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
) -> ConformanceJob:
    body = _check_request(await request.body())
    job, _ = await service.request_check(session, settings, queue, dataset_id, body.model_id)
    if service.outcome_id_of(job) is not None:
        response.status_code = status.HTTP_200_OK
    response.headers["Location"] = f"{router.prefix}/conformance-jobs/{job.id}"
    return ConformanceJob.of(job)


def _results_page(
    found: list[service.StoredResult], after: tuple[datetime, uuid.UUID] | None, scope: str
) -> ConformanceResultPage:
    return ConformanceResultPage(
        items=[ConformanceResultSummary.of(stored) for stored in found],
        next_cursor=encode_cursor([after[0].isoformat(), str(after[1])], scope=scope)
        if after is not None
        else None,
    )


@router.get(
    "/datasets/{dataset_id}/conformance",
    summary="The conformance results of a dataset, newest first",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_dataset_conformance_results(
    dataset_id: DatasetId,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: ResultLimit = 50,
) -> ConformanceResultPage:
    scope = cursor_scope("conformance-results-of-dataset/1", dataset_id)
    found, after = await service.list_results_of_dataset(
        session,
        dataset_id,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return _results_page(found, after, scope)


@router.get(
    "/reference-models/{model_id}/conformance",
    summary="The conformance results of a reference model, newest first",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def list_model_conformance_results(
    model_id: ModelId,
    session: Session,
    settings: AppSettings,
    cursor: Cursor = None,
    limit: ResultLimit = 50,
) -> ConformanceResultPage:
    scope = cursor_scope("conformance-results-of-model/1", model_id)
    found, after = await service.list_results_of_model(
        session,
        model_id,
        after=_created_key(cursor, scope),
        limit=limit,
        timeout_ms=settings.provenance_timeout_ms,
    )
    return _results_page(found, after, scope)


@router.get(
    "/conformance-jobs/{job_id}",
    summary="A conformance job: its status, and its result once completed",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_conformance_job(
    job_id: JobId, session: Session, settings: AppSettings
) -> ConformanceJob:
    return ConformanceJob.of(await service.get_job(session, job_id, settings.provenance_timeout_ms))


@router.get(
    "/conformance-results/{result_id}",
    summary="A conformance result: every total, with its identity and budgets",
    responses={status.HTTP_404_NOT_FOUND: NOT_FOUND},
)
async def get_conformance_result(
    result_id: ResultId, session: Session, settings: AppSettings
) -> ConformanceResult:
    return ConformanceResult.detailed(
        await service.get_result(session, result_id, settings.provenance_timeout_ms)
    )
