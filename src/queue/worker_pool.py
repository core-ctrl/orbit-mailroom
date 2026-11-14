"""
Worker Pool for Orbit Mailroom.

Runs configurable background worker threads to process queued support emails
concurrently without blocking inbox ingestion.
"""

from __future__ import annotations
import time
import threading
from typing import Any, Callable, Dict, List, Optional

from src.queue.job_queue import JobQueue
from src.utils.logger import get_logger

logger = get_logger(__name__)


class WorkerPool:
    """Manages worker threads pulling jobs from the SQLite job queue."""

    def __init__(
        self,
        job_queue: JobQueue,
        worker_count: int = 2,
        process_fn: Optional[Callable[[Dict[str, Any]], None]] = None,
        poll_interval: float = 0.5,
        shutdown_grace_period_s: float = 25.0,
    ) -> None:
        self.queue = job_queue
        self.worker_count = max(1, worker_count)
        self.process_fn = process_fn
        self.poll_interval = poll_interval
        self.shutdown_grace_period_s = max(0.0, float(shutdown_grace_period_s))
        self._stop_event = threading.Event()
        self._threads: List[threading.Thread] = []

    def start(self) -> None:
        """Launch worker threads."""
        self._stop_event.clear()
        self.queue.recover_stale_jobs()

        for i in range(self.worker_count):
            worker_id = f"worker-{i+1}"
            t = threading.Thread(
                target=self._worker_loop,
                args=(worker_id,),
                name=worker_id,
                daemon=True,
            )
            self._threads.append(t)
            t.start()

        logger.info("WorkerPool started with %d worker(s).", self.worker_count)

    def stop(self, timeout: Optional[float] = None) -> None:
        """Signal workers to stop, wait up to grace period for in-flight jobs to complete,
        and requeue ONLY unfinished in-flight jobs."""
        logger.info("Stopping WorkerPool...")
        self._stop_event.set()
        effective_timeout = self.shutdown_grace_period_s if timeout is None else max(0.0, float(timeout))
        deadline = time.monotonic() + effective_timeout

        for t in self._threads:
            remaining = max(0.0, deadline - time.monotonic())
            t.join(timeout=remaining)

        self._threads.clear()
        requeued = self.queue.requeue_in_flight_jobs()
        if requeued > 0:
            logger.info("WorkerPool: Safely requeued %d unfinished in-flight job(s) for next run.", requeued)
        logger.info("WorkerPool stopped.")

    def run_until_empty(self, max_wait: float = 60.0) -> int:
        """Run until all pending and processing jobs in the queue are completed."""
        start = time.time()
        while time.time() - start < max_wait:
            stats = self.queue.get_queue_stats()
            if stats["pending"] == 0 and stats["processing"] == 0:
                break
            time.sleep(0.2)
        return self.queue.get_queue_stats()["done"]

    def _worker_loop(self, worker_id: str) -> None:
        logger.debug("[%s] Worker thread running.", worker_id)
        while not self._stop_event.is_set():
            job = self.queue.fetch_next_job(worker_id)
            if not job:
                time.sleep(self.poll_interval)
                continue

            job_id = job["job_id"]
            email_id = job["email_id"]
            logger.info("[%s] Processing job %d for email_id=%s", worker_id, job_id, email_id)

            try:
                if self.process_fn:
                    self.process_fn(job["payload"])
                self.queue.mark_done(job_id)
                logger.info("[%s] Completed job %d (email_id=%s)", worker_id, job_id, email_id)
            except Exception as exc:
                logger.error("[%s] Job %d failed: %s", worker_id, job_id, exc, exc_info=True)
                self.queue.mark_failed(job_id, str(exc))

