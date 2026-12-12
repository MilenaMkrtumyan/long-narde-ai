from __future__ import annotations

import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from ..ai.base import SearchCancelled

JobFn = Callable[[Callable[[float, str], None], Callable[[], bool], "Job"], Any]


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"
    progress: float = 0.0
    message: str = ""
    result: Any = None
    error: Optional[str] = None
    partial: dict = field(default_factory=dict)
    created: float = field(default_factory=time.time)
    finished: Optional[float] = None
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def view(self, include_result: bool = True) -> dict:
        d = {
            "id": self.id, "kind": self.kind, "status": self.status,
            "progress": self.progress, "message": self.message, "error": self.error,
            "partial": self.partial,
        }
        if include_result and self.status == "done":
            d["result"] = self.result
        return d


class JobManager:

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._pools = {
            "interactive": ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai"),
            "experiment": ThreadPoolExecutor(max_workers=1, thread_name_prefix="exp"),
        }

    def submit(self, kind: str, fn: JobFn, queue: str = "interactive") -> Job:
        job = Job(id=uuid.uuid4().hex[:12], kind=kind)
        with self._lock:
            self._jobs[job.id] = job
            self._gc()
        self._pools[queue].submit(self._run, job, fn)
        return job

    def _run(self, job: Job, fn: JobFn) -> None:
        if job.cancel_event.is_set():
            job.status = "cancelled"
            return
        job.status = "running"

        def progress(frac: float, msg: str) -> None:
            job.progress = max(0.0, min(1.0, frac))
            job.message = msg

        try:
            job.result = fn(progress, job.cancel_event.is_set, job)
            job.progress = 1.0
            job.status = "done"
        except SearchCancelled:
            job.status = "cancelled"
        except Exception as exc:
            job.status = "error"
            job.error = f"{type(exc).__name__}: {exc}"
            traceback.print_exc()
        finally:
            job.finished = time.time()

    def get(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if job is None:
            return False
        job.cancel_event.set()
        if job.status == "queued":
            job.status = "cancelled"
        return True

    def _gc(self) -> None:
        now = time.time()
        stale = [k for k, j in self._jobs.items() if j.finished and now - j.finished > 3600]
        for k in stale:
            del self._jobs[k]

    def shutdown(self) -> None:
        for job in self._jobs.values():
            job.cancel_event.set()
        for pool in self._pools.values():
            pool.shutdown(wait=False, cancel_futures=True)
