"""How the API and the reconciler hand an ingestion job to the workers."""

from celery import Celery

from pulse.leasing import CeleryJobQueue as _CeleryJobQueue
from pulse.leasing import JobQueue

__all__ = ["TASK_NAME", "CeleryJobQueue", "JobQueue"]

TASK_NAME = "pulse.ingestion.run"


class CeleryJobQueue(_CeleryJobQueue):
    def __init__(self, app: Celery) -> None:
        super().__init__(app, TASK_NAME)
