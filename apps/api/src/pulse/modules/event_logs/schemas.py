"""HTTP representations of datasets and events."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from pulse.modules.event_logs.models import Dataset, Event, Lifecycle, SourceFormat
from pulse.pseudonyms import ResourceLabel


class DatasetSource(BaseModel):
    filename: str = Field(description="Display name as uploaded; never used as a path.")
    format: SourceFormat
    sha256: str
    bytes: int


class DatasetSummary(BaseModel):
    id: uuid.UUID
    name: str
    version: int
    source: DatasetSource
    event_count: int
    case_count: int
    activity_count: int
    earliest_timestamp: datetime | None
    latest_timestamp: datetime | None
    published_at: datetime

    @classmethod
    def of(cls, dataset: Dataset) -> "DatasetSummary":
        return cls.model_validate(_summary_fields(dataset))


class DatasetDetail(DatasetSummary):
    parser_version: str
    ingestion_settings: dict[str, Any] = Field(
        description="Mapping and options the source was imported with."
    )

    @classmethod
    def of(cls, dataset: Dataset) -> "DatasetDetail":
        return cls.model_validate(
            {
                **_summary_fields(dataset),
                "parser_version": dataset.parser_version,
                "ingestion_settings": dataset.ingestion_settings,
            }
        )


def _summary_fields(dataset: Dataset) -> dict[str, Any]:
    return {
        "id": dataset.id,
        "name": dataset.name,
        "version": dataset.version,
        "source": {
            "filename": dataset.source_filename,
            "format": dataset.source_format,
            "sha256": dataset.source_sha256,
            "bytes": dataset.source_bytes,
        },
        "event_count": dataset.event_count,
        "case_count": dataset.case_count,
        "activity_count": dataset.activity_count,
        "earliest_timestamp": dataset.earliest_timestamp,
        "latest_timestamp": dataset.latest_timestamp,
        "published_at": dataset.published_at,
    }


class EventRecord(BaseModel):
    event_id: uuid.UUID
    source_sequence: int = Field(description="1-based position of the record in the source.")
    case_id: str
    activity: str
    timestamp: datetime = Field(description="UTC.")
    resource: str | None
    lifecycle: Lifecycle | None
    attributes: dict[str, Any] | None

    @classmethod
    def of(cls, event: Event, label: ResourceLabel) -> "EventRecord":
        return cls(
            event_id=event.event_id,
            source_sequence=event.source_sequence,
            case_id=event.case_id,
            activity=event.activity,
            timestamp=event.timestamp,
            resource=label(event.resource),
            lifecycle=event.lifecycle,
            attributes=event.attributes,
        )


class EventPage(BaseModel):
    items: list[EventRecord]
    next_cursor: str | None = Field(
        description="Pass as `cursor` to get the next page; null on the last page."
    )
