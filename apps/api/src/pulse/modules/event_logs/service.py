"""Public interface of Event Log Management.

* Async reads (``list_datasets``, ``get_dataset``, ``list_events``, ``delete_dataset``)
  serve the HTTP API.
* ``DatasetWriter`` is the only way other modules write events. It works on a synchronous
  connection that the caller owns, so the caller decides the transaction boundaries.
"""

import hashlib
import io
import json
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Any, Literal, cast

import polars as pl
from psycopg import sql
from psycopg.errors import QueryCanceled
from sqlalchemy import (
    Connection,
    Table,
    and_,
    delete,
    func,
    insert,
    literal,
    select,
    text,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError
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
    "ANALYSIS_EVENT_SCHEMA",
    "EVENT_COLUMNS",
    "ActivityMatch",
    "CaseCount",
    "DatasetIdentity",
    "DatasetNotFoundError",
    "DatasetWriter",
    "EventCursor",
    "EventFacts",
    "EventPair",
    "Lifecycle",
    "ProvenanceTimeoutError",
    "PublishedStats",
    "SourceFormat",
    "StagingDataset",
    "activity_cases",
    "activity_events",
    "delete_dataset",
    "get_dataset",
    "get_dataset_identity",
    "list_datasets",
    "list_events",
    "lock_published_dataset",
    "read_analysis_events",
    "read_attribute_events",
    "read_dataset_identity",
    "read_resource_events",
    "read_trace_events",
    "transition_cases",
    "transition_pairs",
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

    def encode(self, scope: str) -> str:
        key = [self.case_id, self.timestamp.isoformat(), self.source_sequence]
        return encode_cursor(key, scope=scope)

    @classmethod
    def decode(cls, token: str, scope: str) -> "EventCursor":
        case_id, timestamp, sequence = decode_cursor(token, 3, scope=scope)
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


# --- Reads for analysis (Process Discovery) -----------------------------------------------
#
# Other modules analyse events through these functions only. Bulk reads are synchronous
# (workers); provenance reads are async, paginated and bounded (the HTTP API).


@dataclass(frozen=True)
class DatasetIdentity:
    """What identifies a published dataset's content. Published datasets are immutable
    (database triggers), so the ID determines the events; the rest guards against a
    mistaken identity."""

    id: uuid.UUID
    name: str
    version: int
    source_sha256: str
    parser_version: str
    event_count: int
    case_count: int
    activity_count: int

    def fingerprint(self) -> str:
        content = {
            "dataset_id": str(self.id),
            "source_sha256": self.source_sha256,
            "parser_version": self.parser_version,
            "event_count": self.event_count,
        }
        raw = json.dumps(content, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode()).hexdigest()


def _identity_query(dataset_id: uuid.UUID) -> Any:
    return select(
        Dataset.id,
        Dataset.name,
        Dataset.version,
        Dataset.source_sha256,
        Dataset.parser_version,
        Dataset.event_count,
        Dataset.case_count,
        Dataset.activity_count,
    ).where(Dataset.id == dataset_id, Dataset.state == DatasetState.PUBLISHED)


async def get_dataset_identity(session: AsyncSession, dataset_id: uuid.UUID) -> DatasetIdentity:
    row = (await session.execute(_identity_query(dataset_id))).one_or_none()
    if row is None:
        raise DatasetNotFoundError(f"No published dataset with id {dataset_id}.")
    return DatasetIdentity(*row)


def read_dataset_identity(connection: Connection, dataset_id: uuid.UUID) -> DatasetIdentity | None:
    row = connection.execute(_identity_query(dataset_id)).one_or_none()
    return DatasetIdentity(*row) if row is not None else None


def lock_published_dataset(connection: Connection, dataset_id: uuid.UUID) -> bool:
    """Hold the dataset until the caller's transaction ends; False if it no longer exists.

    ``FOR KEY SHARE`` lets readers through but makes a deletion wait, so results derived
    from the dataset can be stored without racing its removal.
    """
    found = connection.scalar(
        select(Dataset.id)
        .where(Dataset.id == dataset_id, Dataset.state == DatasetState.PUBLISHED)
        .with_for_update(key_share=True)
    )
    return found is not None


TRACE_EVENT_SCHEMA = {
    "case_id": pl.String(),
    "activity": pl.String(),
    "lifecycle": pl.String(),
    "timestamp_us": pl.Int64(),
    "source_sequence": pl.Int64(),
}


def read_trace_events(connection: Connection, dataset_id: uuid.UUID) -> pl.DataFrame:
    """Every event of a dataset, in no particular order, as a Polars frame.

    Columns: case_id, activity, lifecycle (text or null), timestamp (UTC, microseconds)
    and source_sequence. Read with ``COPY … TO STDOUT`` into an in-memory CSV buffer,
    which is parsed once it is complete: peak memory holds the buffer and the frame.
    Ordering is left to the caller, so its cost can be measured separately. Run it in a
    REPEATABLE READ transaction for a consistent snapshot.
    """
    statement = (
        "COPY (SELECT case_id, activity, lifecycle,"
        " (extract(epoch FROM timestamp) * 1000000)::bigint, source_sequence"
        " FROM event WHERE dataset_id = %s) TO STDOUT (FORMAT csv)"
    )
    buffer = io.BytesIO()
    raw = connection.connection.driver_connection
    with raw.cursor() as cursor, cursor.copy(statement, (dataset_id,)) as copy:  # type: ignore[union-attr]
        for chunk in copy:
            buffer.write(chunk)
    if buffer.tell() == 0:
        frame = pl.DataFrame(schema=TRACE_EVENT_SCHEMA)
    else:
        buffer.seek(0)
        frame = pl.read_csv(
            buffer,
            has_header=False,
            new_columns=list(TRACE_EVENT_SCHEMA),
            schema=TRACE_EVENT_SCHEMA,
        )
    return frame.select(
        "case_id",
        "activity",
        "lifecycle",
        pl.col("timestamp_us").cast(pl.Datetime("us", "UTC")).alias("timestamp"),
        "source_sequence",
    )


ANALYSIS_EVENT_SCHEMA = {
    **TRACE_EVENT_SCHEMA,
    "event_id": pl.String(),
    "resource": pl.String(),
}


def read_analysis_events(connection: Connection, dataset_id: uuid.UUID) -> pl.DataFrame:
    """Every event of a dataset for temporal analysis (Process Analytics), unordered.

    The columns of ``read_trace_events``, plus each event's ``event_id`` (text) and its
    ``resource`` (text or null), so results can name the events they come from. Read
    the same way: ``COPY`` into memory, in the caller's REPEATABLE READ snapshot.
    """
    statement = (
        "COPY (SELECT case_id, activity, lifecycle,"
        " (extract(epoch FROM timestamp) * 1000000)::bigint, source_sequence,"
        " event_id::text, resource"
        " FROM event WHERE dataset_id = %s) TO STDOUT (FORMAT csv)"
    )
    buffer = io.BytesIO()
    raw = connection.connection.driver_connection
    with raw.cursor() as cursor, cursor.copy(statement, (dataset_id,)) as copy:  # type: ignore[union-attr]
        for chunk in copy:
            buffer.write(chunk)
    if buffer.tell() == 0:
        frame = pl.DataFrame(schema=ANALYSIS_EVENT_SCHEMA)
    else:
        buffer.seek(0)
        frame = pl.read_csv(
            buffer,
            has_header=False,
            new_columns=list(ANALYSIS_EVENT_SCHEMA),
            schema=ANALYSIS_EVENT_SCHEMA,
        )
    return frame.select(
        "case_id",
        "activity",
        "lifecycle",
        pl.col("timestamp_us").cast(pl.Datetime("us", "UTC")).alias("timestamp"),
        "source_sequence",
        "event_id",
        "resource",
    )


def read_resource_events(connection: Connection, dataset_id: uuid.UUID) -> pl.DataFrame:
    """Every event of a dataset with its resource, for the organisational analysis, unordered.

    The columns of ``read_trace_events``, plus the event's ``resource`` (text or null). Read
    the same way: ``COPY`` into memory, in the caller's REPEATABLE READ snapshot.
    """
    statement = (
        "COPY (SELECT case_id, activity, lifecycle,"
        " (extract(epoch FROM timestamp) * 1000000)::bigint, source_sequence, resource"
        " FROM event WHERE dataset_id = %s) TO STDOUT (FORMAT csv)"
    )
    schema = {**TRACE_EVENT_SCHEMA, "resource": pl.String()}
    buffer = io.BytesIO()
    raw = connection.connection.driver_connection
    with raw.cursor() as cursor, cursor.copy(statement, (dataset_id,)) as copy:  # type: ignore[union-attr]
        for chunk in copy:
            buffer.write(chunk)
    if buffer.tell() == 0:
        frame = pl.DataFrame(schema=schema)
    else:
        buffer.seek(0)
        frame = pl.read_csv(buffer, has_header=False, new_columns=list(schema), schema=schema)
    return frame.select(
        "case_id",
        "activity",
        "lifecycle",
        pl.col("timestamp_us").cast(pl.Datetime("us", "UTC")).alias("timestamp"),
        "source_sequence",
        "resource",
    )


def read_attribute_events(
    connection: Connection, dataset_id: uuid.UUID, attributes: Sequence[str]
) -> pl.DataFrame:
    """Every event of a dataset with up to four of its attributes, for the SLA evaluation.

    The columns of ``read_trace_events``, plus for the attribute at index ``i`` of
    ``attributes``, from 0, ``value_i`` and ``recorded_i``. ``value_i`` is the text of a text,
    and the form that PostgreSQL writes of a number or a boolean. A list or an object is
    recorded and has no text; an attribute that the event does not have is not recorded. The
    names reach the query as parameters. Read like ``read_trace_events``, unordered.
    """
    # The two columns of one attribute. A JSON null is not stored by any import.
    columns = sql.SQL(
        ", CASE WHEN jsonb_typeof(attributes -> %s::text) IN ('string', 'number', 'boolean')"
        " THEN attributes ->> %s::text END,"
        " coalesce(jsonb_typeof(attributes -> %s::text) <> 'null', false)::int"
    )
    parameters: list[str | uuid.UUID] = []
    schema: dict[str, pl.DataType] = dict(TRACE_EVENT_SCHEMA)
    for index, name in enumerate(attributes):
        parameters.extend([name, name, name])
        schema[f"value_{index}"] = pl.String()
        schema[f"recorded_{index}"] = pl.Int8()
    parameters.append(dataset_id)
    statement = sql.SQL(
        "COPY (SELECT case_id, activity, lifecycle,"
        " (extract(epoch FROM timestamp) * 1000000)::bigint, source_sequence{}"
        " FROM event WHERE dataset_id = %s) TO STDOUT (FORMAT csv)"
    ).format(sql.SQL("").join([columns] * len(attributes)))
    buffer = io.BytesIO()
    raw = connection.connection.driver_connection
    with raw.cursor() as cursor, cursor.copy(statement, parameters) as copy:  # type: ignore[union-attr]
        for chunk in copy:
            buffer.write(chunk)
    if buffer.tell() == 0:
        frame = pl.DataFrame(schema=schema)
    else:
        buffer.seek(0)
        frame = pl.read_csv(buffer, has_header=False, new_columns=list(schema), schema=schema)
    return frame.select(
        "case_id",
        "activity",
        "lifecycle",
        pl.col("timestamp_us").cast(pl.Datetime("us", "UTC")).alias("timestamp"),
        "source_sequence",
        *(
            expression
            for index in range(len(attributes))
            for expression in (
                pl.col(f"value_{index}"),
                pl.col(f"recorded_{index}").cast(pl.Boolean),
            )
        ),
    )


class ProvenanceTimeoutError(PulseError):
    status = HTTPStatus.SERVICE_UNAVAILABLE
    title = "Provenance query took too long"
    code = "provenance-timeout"


@dataclass(frozen=True)
class ActivityMatch:
    """Events of one activity: with one lifecycle transition (``None`` meaning events
    without one), or with any (``any_lifecycle``)."""

    activity: str
    lifecycle: Lifecycle | None = None
    any_lifecycle: bool = False

    def condition(self, table: Any) -> Any:
        clauses = [table.c.activity == self.activity]
        if not self.any_lifecycle:
            clauses.append(
                table.c.lifecycle.is_(None)
                if self.lifecycle is None
                else table.c.lifecycle == self.lifecycle
            )
        return and_(*clauses)


@dataclass(frozen=True)
class EventFacts:
    event_id: uuid.UUID
    case_id: str
    activity: str
    lifecycle: Lifecycle | None
    timestamp: datetime
    source_sequence: int
    resource: str | None


@dataclass(frozen=True)
class CaseCount:
    case_id: str
    count: int


@dataclass(frozen=True)
class EventPair:
    case_id: str
    source: EventFacts
    target: EventFacts


_EVENT = cast(Table, Event.__table__)
_FACT_COLUMNS = (
    "event_id",
    "case_id",
    "activity",
    "lifecycle",
    "timestamp",
    "source_sequence",
    "resource",
)


def _facts(row: Any, prefix: str = "") -> EventFacts:
    return EventFacts(*(row._mapping[f"{prefix}{name}"] for name in _FACT_COLUMNS))


async def _bounded(session: AsyncSession, timeout_ms: int, query: Any) -> Sequence[Any]:
    """Run a provenance query under a statement timeout (this transaction only)."""
    await session.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))
    try:
        return (await session.execute(query)).all()
    except DBAPIError as exc:
        if isinstance(exc.orig, QueryCanceled):
            raise ProvenanceTimeoutError(
                f"The query was stopped after {timeout_ms} ms; try a smaller page."
            ) from exc
        raise


def _neighbour(anchor: Any, direction: Literal["next", "previous"]) -> Any:
    """The event directly after (or before) ``anchor`` in its case, in canonical order."""
    other = _EVENT.alias("neighbour")
    anchor_key = tuple_(anchor.c.timestamp, anchor.c.source_sequence)
    other_key = tuple_(other.c.timestamp, other.c.source_sequence)
    order: tuple[Any, ...]
    if direction == "next":
        position = other_key > anchor_key
        order = (other.c.timestamp, other.c.source_sequence)
    else:
        position = other_key < anchor_key
        order = (other.c.timestamp.desc(), other.c.source_sequence.desc())
    return (
        select(*(other.c[name] for name in _FACT_COLUMNS))
        .where(
            other.c.dataset_id == anchor.c.dataset_id,
            other.c.case_id == anchor.c.case_id,
            position,
        )
        .order_by(*order)
        .limit(1)
        .lateral("neighbour")
    )


async def activity_events(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    match: ActivityMatch,
    *,
    after: EventCursor | None,
    limit: int,
    timeout_ms: int,
) -> tuple[list[EventFacts], EventCursor | None]:
    """The events of an activity, in canonical trace order."""
    order = (_EVENT.c.case_id, _EVENT.c.timestamp, _EVENT.c.source_sequence)
    query = select(*(_EVENT.c[name] for name in _FACT_COLUMNS)).where(
        _EVENT.c.dataset_id == dataset_id, match.condition(_EVENT)
    )
    if after is not None:
        query = query.where(
            tuple_(*order) > tuple_(after.case_id, after.timestamp, after.source_sequence)
        )
    rows = await _bounded(session, timeout_ms, query.order_by(*order).limit(limit + 1))
    page = [_facts(row) for row in rows[:limit]]
    more = len(rows) > limit
    cursor = (
        EventCursor(page[-1].case_id, page[-1].timestamp, page[-1].source_sequence)
        if more
        else None
    )
    return page, cursor


async def activity_cases(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    match: ActivityMatch,
    *,
    after: str | None,
    limit: int,
    timeout_ms: int,
) -> tuple[list[CaseCount], str | None]:
    """Cases with at least one event of the activity, and how many, by case ID."""
    query = (
        select(_EVENT.c.case_id, func.count())
        .where(_EVENT.c.dataset_id == dataset_id, match.condition(_EVENT))
        .group_by(_EVENT.c.case_id)
        .order_by(_EVENT.c.case_id)
        .limit(limit + 1)
    )
    if after is not None:
        query = query.where(_EVENT.c.case_id > after)
    rows = await _bounded(session, timeout_ms, query)
    page = [CaseCount(row[0], row[1]) for row in rows[:limit]]
    return page, (page[-1].case_id if len(rows) > limit else None)


Driver = Literal["source", "target"]


@dataclass(frozen=True)
class _Pairs:
    """One formulation of the adjacent-pair query. The *driver* is the end whose events
    are scanned (in canonical order); the other end is found by a one-row lookup."""

    joined: Any
    conditions: tuple[Any, ...]
    driver: Any
    source: Any
    target: Any


def _adjacent_pairs(
    dataset_id: uuid.UUID, source: ActivityMatch, target: ActivityMatch, drive_from: Driver
) -> _Pairs:
    if drive_from == "source":
        following = _neighbour(_EVENT, "next")
        conditions = (
            _EVENT.c.dataset_id == dataset_id,
            source.condition(_EVENT),
            target.condition(following),
        )
        return _Pairs(_EVENT.join(following, literal(True)), conditions, _EVENT, _EVENT, following)
    preceding = _neighbour(_EVENT, "previous")
    conditions = (
        _EVENT.c.dataset_id == dataset_id,
        target.condition(_EVENT),
        source.condition(preceding),
    )
    return _Pairs(_EVENT.join(preceding, literal(True)), conditions, _EVENT, preceding, _EVENT)


async def transition_pairs(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    source: ActivityMatch,
    target: ActivityMatch,
    *,
    after: EventCursor | None,
    limit: int,
    timeout_ms: int,
    drive_from: Driver = "source",
) -> tuple[list[EventPair], EventCursor | None]:
    """Adjacent event pairs (source, then directly target), in canonical order.

    Uses the same adjacency as discovery: the next event of the same case in canonical
    order, whatever its activity. ``drive_from`` picks the end whose events are scanned:
    the rarer one is far cheaper (ADR-0020). Both give the same pairs in the same order,
    because within a case the successor of a later event is itself later. The cursor is
    the driving end's position.
    """
    pairs = _adjacent_pairs(dataset_id, source, target, drive_from)
    driver = pairs.driver
    order = (driver.c.case_id, driver.c.timestamp, driver.c.source_sequence)
    query = (
        select(
            *(pairs.source.c[name].label(f"s_{name}") for name in _FACT_COLUMNS),
            *(pairs.target.c[name].label(f"t_{name}") for name in _FACT_COLUMNS),
        )
        .select_from(pairs.joined)
        .where(*pairs.conditions)
    )
    if after is not None:
        query = query.where(
            tuple_(*order) > tuple_(after.case_id, after.timestamp, after.source_sequence)
        )
    rows = await _bounded(session, timeout_ms, query.order_by(*order).limit(limit + 1))
    page = [EventPair(row.s_case_id, _facts(row, "s_"), _facts(row, "t_")) for row in rows[:limit]]
    last = page[-1] if page and len(rows) > limit else None
    anchor = None if last is None else (last.source if drive_from == "source" else last.target)
    cursor = (
        EventCursor(anchor.case_id, anchor.timestamp, anchor.source_sequence) if anchor else None
    )
    return page, cursor


async def transition_cases(
    session: AsyncSession,
    dataset_id: uuid.UUID,
    source: ActivityMatch,
    target: ActivityMatch,
    *,
    after: str | None,
    limit: int,
    timeout_ms: int,
    drive_from: Driver = "source",
) -> tuple[list[CaseCount], str | None]:
    """Cases with at least one such adjacent pair, and how many, by case ID."""
    pairs = _adjacent_pairs(dataset_id, source, target, drive_from)
    case = pairs.driver.c.case_id
    query = (
        select(case, func.count())
        .select_from(pairs.joined)
        .where(*pairs.conditions)
        .group_by(case)
        .order_by(case)
        .limit(limit + 1)
    )
    if after is not None:
        query = query.where(case > after)
    rows = await _bounded(session, timeout_ms, query)
    page = [CaseCount(row[0], row[1]) for row in rows[:limit]]
    return page, (page[-1].case_id if len(rows) > limit else None)
