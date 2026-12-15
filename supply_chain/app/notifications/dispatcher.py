from threading import Lock

from app.schemas.models import NotificationJob, NotificationResult


class MockDispatcher:
    def __init__(self):
        self._lock = Lock()
        self._results: dict[str, NotificationResult] = {}

    def dispatch(self, job: NotificationJob) -> NotificationResult:
        key = str(job.id)
        with self._lock:
            if key not in self._results:
                self._results[key] = NotificationResult(
                    job_id=job.id,
                    status="SIMULATED",
                    reference="synthetic/preview",
                )
            return self._results[key]


dispatcher = MockDispatcher()
