"""HTTP routes of Event Log Management."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.database import get_session
from pulse.dependencies import get_app_settings
from pulse.modules.event_logs import service
from pulse.modules.event_logs.schemas import DatasetDetail, DatasetSummary, EventPage, EventRecord
from pulse.pagination import cursor_scope
from pulse.pseudonyms import resource_labels

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]


@router.get("", summary="List published datasets")
async def list_datasets(session: Session) -> list[DatasetSummary]:
    return [DatasetSummary.of(dataset) for dataset in await service.list_datasets(session)]


@router.get("/{dataset_id}", summary="Dataset metadata and provenance")
async def get_dataset(dataset_id: uuid.UUID, session: Session) -> DatasetDetail:
    return DatasetDetail.of(await service.get_dataset(session, dataset_id))


@router.get("/{dataset_id}/events", summary="Events in canonical trace order, paginated")
async def list_events(
    dataset_id: uuid.UUID,
    session: Session,
    settings: AppSettings,
    case_id: Annotated[str | None, Query(max_length=4096, pattern=r"^[^\x00]*$")] = None,
    cursor: Annotated[str | None, Query(max_length=8192)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> EventPage:
    scope = cursor_scope("dataset-events/1", dataset_id, case_id)
    events, next_cursor = await service.list_events(
        session,
        dataset_id,
        case_id=case_id,
        cursor=service.EventCursor.decode(cursor, scope) if cursor else None,
        limit=limit,
    )
    label = resource_labels(settings, dataset_id)
    return EventPage(
        items=[EventRecord.of(event, label) for event in events],
        next_cursor=next_cursor.encode(scope) if next_cursor else None,
    )


@router.delete(
    "/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a dataset and its events (local mode only)",
)
async def delete_dataset(dataset_id: uuid.UUID, session: Session) -> Response:
    await service.delete_dataset(session, dataset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
