"""How the API hands a job to the workers."""

import uuid
from typing import Protocol

from celery import Celery

TASK_NAME = "pulse.ingestion.run"


class JobQueue(Protocol):
    def enqueue(self, job_id: uuid.UUID) -> None: ...


class CeleryJobQueue:
    def __init__(self, app: Celery) -> None:
        self.app = app

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.app.send_task(TASK_NAME, args=[str(job_id)])
