import time
import pytest
from src.queue.job_queue import JobQueue
from src.queue.worker_pool import WorkerPool


def test_job_queue_enqueue_and_claim(tmp_path):
    db_path = str(tmp_path / "test_queue.db")
    queue = JobQueue(db_path)

    raw1 = {"id": "msg-001", "subject": "Test 1", "body": "Body 1"}
    raw2 = {"id": "msg-002", "subject": "Test 2", "body": "Body 2"}

    assert queue.enqueue(raw1) is True
    # Idempotent: duplicate enqueue should return False or be ignored
    assert queue.enqueue(raw1) is False

    assert queue.enqueue(raw2) is True
    stats = queue.get_queue_stats()
    assert stats["pending"] == 2

    # Worker 1 claims job
    job = queue.fetch_next_job("worker-1")
    assert job is not None
    assert job["email_id"] == "msg-001"

    # Mark done
    queue.mark_done(job["job_id"])
    stats2 = queue.get_queue_stats()
    assert stats2["pending"] == 1
    assert stats2["done"] == 1


def test_job_queue_failure_and_dead_letter(tmp_path):
    db_path = str(tmp_path / "test_fail.db")
    queue = JobQueue(db_path, max_retries=2)

    queue.enqueue({"id": "msg-fail", "subject": "Fail", "body": "Fail"})
    job = queue.fetch_next_job("worker-1")
    assert job is not None

    # First failure -> state 'failed'
    queue.mark_failed(job["job_id"], "Error 1")
    stats = queue.get_queue_stats()
    assert stats["failed"] == 1

    # Retry all failed
    assert queue.retry_all_failed() == 1
    job_retry = queue.fetch_next_job("worker-1")
    assert job_retry is not None

    # Second failure reaches max_retries -> dead_letter
    queue.mark_failed(job_retry["job_id"], "Fatal Error")
    stats2 = queue.get_queue_stats()
    assert stats2["dead_letter"] == 1


def test_worker_pool_processes_batch_concurrently(tmp_path):
    db_path = str(tmp_path / "test_pool.db")
    queue = JobQueue(db_path)

    # Enqueue a batch of 10 test emails
    batch = [{"id": f"batch-{i}", "subject": f"Inquiry {i}", "body": f"Text {i}"} for i in range(10)]
    enqueued = queue.enqueue_batch(batch)
    assert enqueued == 10

    processed_ids = []

    def mock_process(raw):
        time.sleep(0.05)  # simulate brief work
        processed_ids.append(raw["id"])

    # Launch 3 workers
    pool = WorkerPool(job_queue=queue, worker_count=3, process_fn=mock_process, poll_interval=0.05)
    pool.start()
    pool.run_until_empty(max_wait=10.0)
    pool.stop()

    assert len(processed_ids) == 10
    stats = queue.get_queue_stats()
    assert stats["done"] == 10
    assert stats["pending"] == 0

