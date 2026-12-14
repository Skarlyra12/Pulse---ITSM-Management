"""Public interface of Data Ingestion for the HTTP API (async)."""

import json
import re
import uuid
from collections.abc import Sequence
from http import HTTPStatus
from itertools import islice
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.errors import PulseError
from pulse.modules.event_logs.service import SourceFormat
from pulse.modules.ingestion import uploads
from pulse.modules.ingestion.models import IngestionJob, IngestionRejection, JobStatus
from pulse.modules.ingestion.options import XES_DEFAULT_MAPPING, FieldMapping, IngestionOptions
from pulse.modules.ingestion.quality import QualityReport
from pulse.modules.ingestion.queue import JobQueue
from pulse.modules.ingestion.schemas import PreviewOptions, PreviewResult
from pulse.modules.ingestion.sources import (
    Limits,
    SourceError,
    detect_format,
    iter_records,
    source_fields,
)
from pulse.pagination import InvalidCursorError, decode_cursor, encode_cursor

PREVIEW_MAX_BYTES = 2 * 1024 * 1024
PREVIEW_RECORDS = 20
PREVIEW_VALUE_CHARS = 200


class InvalidOptionsError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Invalid ingestion options"
    code = "invalid-ingestion-options"


class InvalidSourceError(PulseError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    title = "Unusable source file"
    code = "invalid-source"


class JobNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Ingestion job not found"
    code = "ingestion-job-not-found"


class ReportNotAvailableError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Report not available"
    code = "report-not-available"


class QueueUnavailableError(PulseError):
    status = HTTPStatus.SERVICE_UNAVAILABLE
    title = "Job queue unavailable"
    code = "queue-unavailable"


def parse_options[T: BaseModel](model: type[T], raw: str) -> T:
    try:
        return model.model_validate_json(raw)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or 'options'}: {error['msg']}"
            for error in exc.errors(include_input=False, include_url=False)
        )
        raise InvalidOptionsError(problems) from None


def _check_source(path: Path, head: bytes, options: IngestionOptions) -> SourceFormat:
    try:
        detected = detect_format(head, options.csv.encoding)
        if options.format is not None and options.format != detected:
            msg = f"declared {options.format}, but the content is {detected}"
            raise SourceError("format_mismatch", msg)
        if detected is SourceFormat.CSV:
            columns = set(source_fields(path, detected, options.csv))
            missing = [name for name in options.mapping.source_fields() if name not in columns]
            if missing:
                msg = f"{len(missing)} mapped field(s) are not columns of the file"
                raise SourceError("missing_mapped_field", msg)
    except SourceError as error:
        raise InvalidSourceError(f"{error.code}: {error.detail}") from None
    return detected


async def create_job(
    session: AsyncSession,
    settings: Settings,
    queue: JobQueue,
    upload: UploadFile,
    raw_options: str,
) -> IngestionJob:
    options = parse_options(IngestionOptions, raw_options)
    job_id = uuid.uuid4()
    path = uploads.staged_path(settings.upload_dir, job_id)
    staged = await uploads.stage(upload, path, settings.max_upload_bytes)
    try:
        detected = await run_in_threadpool(_check_source, path, staged.head, options)
        job = IngestionJob(
            id=job_id,
            status=JobStatus.PENDING,
            dataset_name=options.dataset_name,
            source_filename=uploads.display_name(upload.filename),
            source_format=detected.value,
            source_sha256=staged.sha256,
            source_bytes=staged.size,
            options=options.model_dump(mode="json"),
            attempts=0,
            records_processed=0,
        )
        session.add(job)
        await session.commit()
    except BaseException:
        uploads.remove(path)
        raise
    try:
        await run_in_threadpool(queue.enqueue, job_id)
    except Exception as exc:  # broker down: do not leave a job that nobody will run
        await session.execute(
            update(IngestionJob)
            .where(IngestionJob.id == job_id)
            .values(status=JobStatus.FAILED, error_code="enqueue_failed", error_detail="queue down")
        )
        await session.commit()
        uploads.remove(path)
        raise QueueUnavailableError("The job could not be queued; try again shortly.") from exc
    return job


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> IngestionJob:
    job = await session.get(IngestionJob, job_id, populate_existing=True)
    if job is None:
        raise JobNotFoundError(f"No ingestion job with id {job_id}.")
    return job


async def list_jobs(session: AsyncSession, limit: int) -> Sequence[IngestionJob]:
    result = await session.scalars(
        select(IngestionJob).order_by(IngestionJob.created_at.desc(), IngestionJob.id).limit(limit)
    )
    return result.all()


async def get_report(session: AsyncSession, job_id: uuid.UUID) -> QualityReport:
    job = await get_job(session, job_id)
    if job.report is None:
        raise ReportNotAvailableError("The job has not produced a quality report (yet).")
    return QualityReport.model_validate(job.report)


def decode_rejection_cursor(token: str) -> tuple[int, str, str]:
    sequence, reason, field = decode_cursor(token, 3)
    try:
        return int(sequence), str(reason), str(field)
    except (ValueError, TypeError, OverflowError) as exc:
        raise InvalidCursorError("The cursor is not one this API issued.") from exc


async def list_rejections(
    session: AsyncSession,
    job_id: uuid.UUID,
    *,
    reason: str | None,
    cursor: str | None,
    limit: int,
) -> tuple[Sequence[IngestionRejection], str | None]:
    await get_job(session, job_id)
    key = (IngestionRejection.source_sequence, IngestionRejection.reason, IngestionRejection.field)
    query = select(IngestionRejection).where(IngestionRejection.job_id == job_id)
    if reason is not None:
        query = query.where(IngestionRejection.reason == reason)
    if cursor is not None:
        query = query.where(tuple_(*key) > tuple_(*decode_rejection_cursor(cursor)))
    rows = (await session.scalars(query.order_by(*key).limit(limit + 1))).all()
    page = rows[:limit]
    last = page[-1] if page else None
    next_cursor = (
        encode_cursor([last.source_sequence, last.reason, last.field])
        if len(rows) > limit and last
        else None
    )
    return page, next_cursor


# --- Preview ------------------------------------------------------------------------------


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= PREVIEW_VALUE_CHARS else text[: PREVIEW_VALUE_CHARS - 1] + "…"


_HINTS: dict[str, tuple[str, ...]] = {
    "case_id": (
        r"\bcase\b",
        r"\bticket\b",
        r"\bincident\b",
        r"\border\b",
        r"\bnumber\b",
        r"\bid\b",
    ),
    "activity": (
        r"\bactivity\b",
        r"\bevent\b",
        r"\bstep\b",
        r"\btask\b",
        r"\bstate\b",
        r"\bstatus\b",
    ),
    "timestamp": (
        r"\btimestamp\b",
        r"\btime\b",
        r"\bdate\b",
        r"\bupdated\b",
        r"\bcreated\b",
        r"\bat\b",
    ),
    "resource": (
        r"\bresource\b",
        r"\bassign",
        r"\bgroup\b",
        r"\buser\b",
        r"\bagent\b",
        r"\bowner\b",
    ),
    "lifecycle": (r"\blifecycle\b", r"\btransition\b"),
}


def suggest_mapping(fields: list[str], source_format: SourceFormat) -> FieldMapping | None:
    """A starting point for the mapping form. The user confirms or changes it."""
    if source_format is SourceFormat.XES:
        defaults = XES_DEFAULT_MAPPING
        if not {defaults.case_id, defaults.activity, defaults.timestamp} <= set(fields):
            return None
        chosen = {
            "case_id": defaults.case_id,
            "activity": defaults.activity,
            "timestamp": defaults.timestamp,
            "resource": defaults.resource if defaults.resource in fields else None,
            "lifecycle": defaults.lifecycle if defaults.lifecycle in fields else None,
        }
    else:
        normalized = {name: re.sub(r"[_\-:.]+", " ", name.lower()) for name in fields}
        chosen = {}
        taken: set[str] = set()
        for role, patterns in _HINTS.items():
            match = next(
                (
                    name
                    for pattern in patterns
                    for name in fields
                    if name not in taken and re.search(pattern, normalized[name])
                ),
                None,
            )
            chosen[role] = match
            if match:
                taken.add(match)
        if not (chosen["case_id"] and chosen["activity"] and chosen["timestamp"]):
            return None
    used = {value for value in chosen.values() if value}
    try:
        return FieldMapping.model_validate(
            {**chosen, "attributes": [name for name in fields if name not in used][:256]}
        )
    except ValidationError:  # e.g. names over 255 characters: no suggestion, not an error
        return None


def _preview_file(path: Path, options: PreviewOptions) -> PreviewResult:
    head = path.read_bytes()[:8192]
    try:
        detected = detect_format(head, options.csv.encoding)
        if options.format is not None and options.format != detected:
            msg = f"declared {options.format}, but the content is {detected}"
            raise SourceError("format_mismatch", msg)
        if options.partial and detected is SourceFormat.CSV:
            data = path.read_bytes()
            cut = data.rfind(b"\n")
            path.write_bytes(data[: cut + 1] if cut >= 0 else data)
        fields = list(source_fields(path, detected, options.csv))
        records: list[dict[str, Any]] = []
        limits = Limits(max_records=PREVIEW_RECORDS * 10, max_nesting_depth=16)
        try:
            for record in islice(
                iter_records(path, detected, options.csv, limits), PREVIEW_RECORDS
            ):
                if record.error is None:
                    records.append(record.fields)
        except SourceError:
            if not (options.partial and records):  # a cut-off tail is expected in a partial file
                raise
    except SourceError as error:
        raise InvalidSourceError(f"{error.code}: {error.detail}") from None
    if not fields:
        fields = list(dict.fromkeys(name for record in records for name in record))
    return PreviewResult(
        format=detected,
        fields=fields,
        records=[{name: _as_text(record.get(name)) for name in fields} for record in records],
        suggested_mapping=suggest_mapping(fields, detected),
    )


async def preview(settings: Settings, upload: UploadFile, raw_options: str) -> PreviewResult:
    options = parse_options(PreviewOptions, raw_options)
    path = settings.upload_dir / f"preview-{uuid.uuid4()}.upload"
    await uploads.stage(upload, path, PREVIEW_MAX_BYTES)
    try:
        return await run_in_threadpool(_preview_file, path, options)
    finally:
        uploads.remove(path)
