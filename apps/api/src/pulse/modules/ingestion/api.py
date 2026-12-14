"""HTTP routes of Data Ingestion."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import Settings
from pulse.database import get_session
from pulse.dependencies import get_app_settings
from pulse.modules.ingestion import service
from pulse.modules.ingestion.quality import QualityReport
from pulse.modules.ingestion.queue import CeleryJobQueue, JobQueue
from pulse.modules.ingestion.schemas import (
    IngestionJobView,
    PreviewResult,
    RejectionPage,
    RejectionView,
)

router = APIRouter(prefix="/api/v1/ingestions", tags=["ingestion"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]


def get_job_queue(request: Request) -> JobQueue:
    return CeleryJobQueue(request.app.state.celery)


Queue = Annotated[JobQueue, Depends(get_job_queue)]

OPTIONS_HELP = "IngestionOptions as JSON: dataset_name, mapping, policy, csv, timestamp options."


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a source file and start an ingestion job",
    description=(
        "Stages the file and creates a `pending` job, then hands it to the worker queue. "
        "If the queue is unavailable, the job is still accepted and stays `pending`: it "
        "is handed over automatically within a few minutes of the queue recovering. "
        "Poll the job at `Location` for its state."
    ),
)
async def create_ingestion(
    response: Response,
    session: Session,
    settings: AppSettings,
    queue: Queue,
    file: Annotated[UploadFile, File(description="CSV, JSON or XES source.")],
    options: Annotated[str, Form(max_length=65_536, description=OPTIONS_HELP)],
) -> IngestionJobView:
    job = await service.create_job(session, settings, queue, file, options)
    response.headers["Location"] = f"{router.prefix}/{job.id}"
    return IngestionJobView.of(job)


@router.post("/preview", summary="Inspect the structure of a source file without importing it")
async def preview_source(
    settings: AppSettings,
    file: Annotated[UploadFile, File(description="The file, or its first megabytes.")],
    options: Annotated[str, Form(max_length=8192)] = "{}",
) -> PreviewResult:
    return await service.preview(settings, file, options)


@router.get("", summary="Recent ingestion jobs, newest first")
async def list_ingestions(
    session: Session, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[IngestionJobView]:
    return [IngestionJobView.of(job) for job in await service.list_jobs(session, limit)]


@router.get("/{job_id}", summary="Ingestion job status and progress")
async def get_ingestion(job_id: uuid.UUID, session: Session) -> IngestionJobView:
    return IngestionJobView.of(await service.get_job(session, job_id))


@router.get("/{job_id}/report", summary="Data quality report of a finished job")
async def get_report(job_id: uuid.UUID, session: Session) -> QualityReport:
    return await service.get_report(session, job_id)


@router.get("/{job_id}/rejections", summary="Rejected source records, by source position")
async def list_rejections(
    job_id: uuid.UUID,
    session: Session,
    reason: Annotated[str | None, Query(max_length=48, pattern=r"^[a-z_]+$")] = None,
    cursor: Annotated[str | None, Query(max_length=4096)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> RejectionPage:
    rows, next_cursor = await service.list_rejections(
        session, job_id, reason=reason, cursor=cursor, limit=limit
    )
    return RejectionPage(items=[RejectionView.of(row) for row in rows], next_cursor=next_cursor)
