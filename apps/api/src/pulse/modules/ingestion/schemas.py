"""HTTP representations of ingestion jobs, rejections and previews."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from pulse.modules.event_logs.service import SourceFormat
from pulse.modules.ingestion.models import IngestionJob, IngestionRejection, JobStatus
from pulse.modules.ingestion.options import CsvOptions, FieldMapping


class JobSource(BaseModel):
    filename: str
    format: SourceFormat
    sha256: str
    bytes: int


class JobError(BaseModel):
    code: str = Field(examples=["validation_failed"])
    detail: str


class IngestionJobView(BaseModel):
    id: uuid.UUID
    status: JobStatus
    dataset_name: str
    source: JobSource
    policy: str
    attempts: int
    records_processed: int = Field(description="Source records read or events loaded so far.")
    error: JobError | None
    dataset_id: uuid.UUID | None = Field(description="The published dataset, once completed.")
    report_available: bool
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, job: IngestionJob) -> "IngestionJobView":
        return cls(
            id=job.id,
            status=job.status,
            dataset_name=job.dataset_name,
            source=JobSource(
                filename=job.source_filename,
                format=SourceFormat(job.source_format),
                sha256=job.source_sha256,
                bytes=job.source_bytes,
            ),
            policy=str(job.options.get("policy", "strict")),
            attempts=job.attempts,
            records_processed=job.records_processed,
            error=JobError(code=job.error_code, detail=job.error_detail or "")
            if job.error_code
            else None,
            dataset_id=job.dataset_id,
            report_available=job.report is not None,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class RejectionView(BaseModel):
    source_sequence: int
    reason: str
    field: str = Field(description="Empty for record-level reasons.")

    @classmethod
    def of(cls, row: IngestionRejection) -> "RejectionView":
        return cls(source_sequence=row.source_sequence, reason=row.reason, field=row.field)


class RejectionPage(BaseModel):
    items: list[RejectionView]
    next_cursor: str | None


class PreviewOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: SourceFormat | None = None
    csv: CsvOptions = Field(default_factory=CsvOptions)
    partial: bool = Field(
        default=False, description="True when the client sent only the start of the file."
    )


class PreviewResult(BaseModel):
    format: SourceFormat
    fields: list[str]
    records: list[dict[str, str | None]] = Field(
        description="The first records, values shown as text (truncated)."
    )
    suggested_mapping: FieldMapping | None
