"""Public interface of Event Log Management.

* Async reads (``list_datasets``, ``get_dataset``, ``list_events``, ``delete_dataset``)
  serve the HTTP API.
* ``DatasetWriter`` is the only way other modules write events. It works on a synchronous
  connection that the caller owns, so the caller decides the transaction boundaries.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Any

from sqlalchemy import Connection, delete, func, insert, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.errors import PulseError
from pulse.modules.event_logs.models import (
    Dataset,
    DatasetLineage,
    DatasetState,
    Event,
    Lifecycle,
    SourceFormat,
    event_id_for,
)

# Part of this module's public interface: other modules use these, never ``models``.
__all__ = [
    "EVENT_COLUMNS",
    "DatasetNotFoundError",
    "DatasetWriter",
    "EventCursor",
    "Lifecycle",
    "PublishedStats",
    "SourceFormat",
    "StagingDataset",
    "delete_dataset",
    "get_dataset",
    "list_datasets",
    "list_events",
]
from pulse.pagination import InvalidCursorError, decode_cursor, encode_cursor


class DatasetNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Dataset not found"
    code = "dataset-not-found"


# --- Reads -------------------------------------------------------------------------------


async def list_datasets(session: AsyncSession) -> Sequence[Dataset]:
    result = await session.scalars(
        select(Dataset)
        .where(Dataset.state == DatasetState.PUBLISHED)
        .order_by(Dataset.published_at.desc(), Dataset.id)
    )
    return result.all()


async def get_dataset(session: AsyncSession, dataset_id: uuid.UUID) -> Dataset:
    dataset = await session.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.state == DatasetState.PUBLISHED)
    )
    if dataset is None:
        raise DatasetNotFoundError(f"No published dataset with id {dataset_id}.")
    return dataset


@dataclass(frozen=True)
class EventCursor:
    """Position after the last event of a page, in canonical trace order."""

    case_id: str
    timestamp: datetime
    source_sequence: int

    def encode(self) -> str:
        return encode_cursor([self.case_id, self.timestamp.isoformat(), self.source_sequence])

    @classmethod
    def decode(cls, token: str) -> "EventCursor":
        case_id, timestamp, sequence = decode_cursor(token, 3)
        try:
            return cls(str(case_id), datetime.fromisoformat(timestamp), int(sequence))
        except (ValueError, TypeError, OverflowError) as exc:
            raise InvalidCursorError("The cursor is not one this API issued.") from exc


async def list_events(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    *,
    case_id: str | None,
    cursor: EventCursor | None,
    limit: int,
) -> tuple[Sequence[Event], EventCursor | None]:
    """A page of events in canonical trace order: (case_id, timestamp, source_sequence)."""
    await get_dataset(session, dataset_id)
    order = (Event.case_id, Event.timestamp, Event.source_sequence)
    query = select(Event).where(Event.dataset_id == dataset_id)
    if case_id is not None:
        query = query.where(Event.case_id == case_id)
    if cursor is not None:
        query = query.where(
            tuple_(*order) > tuple_(cursor.case_id, cursor.timestamp, cursor.source_sequence)
        )
    rows = (await session.scalars(query.order_by(*order).limit(limit + 1))).all()
    page, more = rows[:limit], len(rows) > limit
    last = page[-1] if page else None
    next_cursor = (
        EventCursor(last.case_id, last.timestamp, last.source_sequence) if more and last else None
    )
    return page, next_cursor


async def delete_dataset(session: AsyncSession, dataset_id: uuid.UUID) -> None:
    """Delete a published dataset and all its events (local mode only; see the write guard)."""
    await get_dataset(session, dataset_id)
    await session.execute(delete(Dataset).where(Dataset.id == dataset_id))
    await session.commit()


# --- Writes (synchronous; the caller owns the transaction) --------------------------------


@dataclass(frozen=True)
class StagingDataset:
    id: uuid.UUID
    name: str
    source_filename: str
    source_format: SourceFormat
    source_sha256: str
    source_bytes: int
    ingestion_settings: dict[str, Any]
    parser_version: str


@dataclass(frozen=True)
class PublishedStats:
    version: int
    event_count: int
    case_count: int
    activity_count: int
    earliest_timestamp: datetime | None
    latest_timestamp: datetime | None


# Column order of rows given to ``DatasetWriter.copy_events`` (without event_id/dataset_id).
EVENT_COLUMNS = (
    "source_sequence",
    "case_id",
    "activity",
    "timestamp",
    "resource",
    "lifecycle",
    "attributes",
)


class DatasetWriter:
    """Stages, loads, publishes and discards datasets."""

    def discard_staging(self, connection: Connection, dataset_id: uuid.UUID) -> bool:
        """Remove an unpublished dataset and its events. Published datasets are untouched."""
        result = connection.execute(
            delete(Dataset).where(Dataset.id == dataset_id, Dataset.state == DatasetState.STAGING)
        )
        return result.rowcount > 0

    def create_staging(self, connection: Connection, dataset: StagingDataset) -> None:
        connection.execute(
            insert(Dataset).values(
                id=dataset.id,
                name=dataset.name,
                state=DatasetState.STAGING,
                source_filename=dataset.source_filename,
                source_format=dataset.source_format,
                source_sha256=dataset.source_sha256,
                source_bytes=dataset.source_bytes,
                ingestion_settings=dataset.ingestion_settings,
                parser_version=dataset.parser_version,
            )
        )

    def copy_events(
        self, connection: Connection, dataset_id: uuid.UUID, rows: Iterable[tuple[Any, ...]]
    ) -> int:
        """Bulk-load events with PostgreSQL COPY. Rows follow ``EVENT_COLUMNS``."""
        columns = ", ".join(("event_id", "dataset_id", *EVENT_COLUMNS))
        raw = connection.connection.driver_connection
        count = 0
        with raw.cursor() as cursor, cursor.copy(f"COPY event ({columns}) FROM STDIN") as copy:  # type: ignore[union-attr]
            for row in rows:
                copy.write_row((event_id_for(dataset_id, row[0]), dataset_id, *row))
                count += 1
        return count

    def publish(self, connection: Connection, dataset_id: uuid.UUID) -> PublishedStats:
        """Make a staged dataset visible. Version numbers count up per dataset name."""
        name = connection.scalar(
            select(Dataset.name)
            .where(Dataset.id == dataset_id, Dataset.state == DatasetState.STAGING)
            .with_for_update()
        )
        if name is None:
            msg = f"dataset {dataset_id} is not staged"
            raise LookupError(msg)
        # Monotonic per name: an atomic upsert on the lineage row. Concurrent imports of one
        # name serialise on that row; a deleted version's number is never reused.
        version = connection.scalar(
            pg_insert(DatasetLineage)
            .values(name=name, last_version=1)
            .on_conflict_do_update(
                index_elements=[DatasetLineage.name],
                set_={"last_version": DatasetLineage.last_version + 1},
            )
            .returning(DatasetLineage.last_version)
        )
        assert version is not None  # noqa: S101  # RETURNING always yields the row
        stats = connection.execute(
            select(
                func.count(),
                func.count(func.distinct(Event.case_id)),
                func.count(func.distinct(Event.activity)),
                func.min(Event.timestamp),
                func.max(Event.timestamp),
            ).where(Event.dataset_id == dataset_id)
        ).one()
        connection.execute(
            update(Dataset)
            .where(Dataset.id == dataset_id)
            .values(
                state=DatasetState.PUBLISHED,
                version=version,
                event_count=stats[0],
                case_count=stats[1],
                activity_count=stats[2],
                earliest_timestamp=stats[3],
                latest_timestamp=stats[4],
                published_at=func.now(),
            )
        )
        return PublishedStats(version, stats[0], stats[1], stats[2], stats[3], stats[4])
