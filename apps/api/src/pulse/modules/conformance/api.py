"""HTTP routes of conformance checking: the reference models (ADR-0044).

The two writes, the import and the deletion, are refused in demo mode and from another site by the
single write guard (ADR-0013), before anything of the request is read.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.database import get_session
from pulse.dependencies import get_app_settings
from pulse.errors import ProblemDetail
from pulse.modules.conformance import service
from pulse.modules.conformance.schemas import (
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
