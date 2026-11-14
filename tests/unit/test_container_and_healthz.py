"""
Unit tests for Container Image, Healthcheck (/healthz), Graceful Shutdown,
and Duplicate-Reply Prevention.
"""

from __future__ import annotations
import json
import time
import threading
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from src.queue.job_queue import JobQueue
from src.queue.worker_pool import WorkerPool
from src.web.server import DashboardHandler
from src.utils.database import DatabaseManager
from src.utils.shutdown import ShutdownCoordinator
from src.main import process_single_email
from src.utils.safety_engine import SafetyEngine
from src.utils.state_manager import StateManager


def test_healthz_endpoint_localhost_details(tmp_path):
    """Verify localhost /healthz reports component health details without exposing secrets."""
    db_path = str(tmp_path / "health_test.db")
    queue = JobQueue(db_path)

    mock_db = MagicMock()
    mock_db.ping.return_value = True

    DashboardHandler.db = mock_db
    DashboardHandler.queue = queue
    DashboardHandler.config = {
        "app": {"name": "Orbit Mailroom", "version": "1.2.0"},
        "ai": {"provider": "ollama", "model": "llama3.2:1b", "api_key": "supersecretkey123"},
        "email": {"username": "support@example.com", "password": "supersecretemailpassword"},
        "safety": {"auto_send": False},
    }

    handler = DashboardHandler.__new__(DashboardHandler)
    handler.path = "/healthz"
    handler.db = mock_db
    handler.queue = queue
    handler.config = DashboardHandler.config
    handler.client_address = ("127.0.0.1", 54321)
    handler.headers = {}

    status_codes = []
    handler.send_response = lambda code: status_codes.append(code)
    handler.send_header = lambda k, v: None
    handler.end_headers = lambda: None
    handler.wfile = BytesIO()

    handler.do_GET()

    assert status_codes[0] == 200
    resp = json.loads(handler.wfile.getvalue().decode("utf-8"))

    assert resp["status"] == "ok"
    assert resp["database"] == "connected"
    assert resp["ai_configured"] is True
    assert resp["email_configured"] is True
    assert resp["safe_mode"] is True
    assert "queue" in resp

    # CRITICAL: Confirm zero secrets are leaked in healthcheck payload
    raw_output = handler.wfile.getvalue().decode("utf-8")
    assert "supersecretkey123" not in raw_output
    assert "supersecretemailpassword" not in raw_output


def test_healthz_endpoint_public_caller_minimal(tmp_path):
    """Verify external callers get minimal status (status: ok) without internal queue/config."""
    db_path = str(tmp_path / "health_public.db")
    queue = JobQueue(db_path)

    mock_db = MagicMock()
    mock_db.ping.return_value = True

    DashboardHandler.db = mock_db
    DashboardHandler.queue = queue
    DashboardHandler.config = {"app": {"version": "1.2.0"}}

    handler = DashboardHandler.__new__(DashboardHandler)
    handler.path = "/healthz"
    handler.db = mock_db
    handler.queue = queue
    handler.config = DashboardHandler.config
    handler.client_address = ("198.51.100.24", 43210)
    handler.headers = {}

    status_codes = []
    handler.send_response = lambda code: status_codes.append(code)
    handler.send_header = lambda k, v: None
    handler.end_headers = lambda: None
    handler.wfile = BytesIO()

    handler.do_GET()

    assert status_codes[0] == 200
    resp = json.loads(handler.wfile.getvalue().decode("utf-8"))
    assert resp == {"status": "ok"}
    assert "queue" not in resp
    assert "database" not in resp
    assert "version" not in resp


def test_healthz_endpoint_database_down_returns_503(tmp_path):
    """Verify /healthz returns HTTP 503 when the database is unreachable."""
    db_path = str(tmp_path / "health_down.db")
    queue = JobQueue(db_path)

    mock_db = MagicMock()
    mock_db.ping.return_value = False

    DashboardHandler.db = mock_db
    DashboardHandler.queue = queue
    DashboardHandler.config = {"app": {"version": "1.2.0"}}

    handler = DashboardHandler.__new__(DashboardHandler)
    handler.path = "/healthz"
    handler.db = mock_db
    handler.queue = queue
    handler.config = DashboardHandler.config
    handler.client_address = ("127.0.0.1", 50000)
    handler.headers = {}

    status_codes = []
    handler.send_response = lambda code: status_codes.append(code)
    handler.send_header = lambda k, v: None
    handler.end_headers = lambda: None
    handler.wfile = BytesIO()

    handler.do_GET()

    assert status_codes[0] == 503
    resp = json.loads(handler.wfile.getvalue().decode("utf-8"))
    assert resp["status"] == "unavailable"


def test_graceful_shutdown_waits_for_inflight_and_requeues_unfinished(tmp_path):
    """Verify stop() waits up to grace period for fast jobs, and ONLY requeues unfinished jobs."""
    db_path = str(tmp_path / "graceful.db")
    queue = JobQueue(db_path)

    # Enqueue two jobs
    queue.enqueue({"id": "fast-job", "subject": "Quick inquiry", "body": "Need quick help"})
    queue.enqueue({"id": "slow-job", "subject": "Long inquiry", "body": "Need deep diagnosis"})

    def mock_processor(payload):
        job_id = payload.get("id")
        if job_id == "fast-job":
            time.sleep(0.05)
        else:
            time.sleep(1.0)

    pool = WorkerPool(job_queue=queue, worker_count=2, process_fn=mock_processor, shutdown_grace_period_s=0.2)
    pool.start()

    # Allow workers to pick up jobs
    time.sleep(0.1)

    # Stop with 0.2s timeout: fast-job will finish, slow-job will exceed deadline and get requeued
    pool.stop(timeout=0.2)

    stats = queue.get_queue_stats()
    assert stats["done"] == 1
    assert stats["processing"] == 0
    assert stats["pending"] == 1

    # Remaining pending job is slow-job
    re_job = queue.fetch_next_job("worker-restart")
    assert re_job is not None
    assert re_job["email_id"] == "slow-job"


def test_duplicate_reply_prevention_on_crash_recovery(tmp_path):
    """Verify that a job interrupted after sending is never sent twice on crash recovery."""
    db_path = str(tmp_path / "dup_prevent.db")
    db = DatabaseManager(db_path)
    db.init()
    queue = JobQueue(db_path)

    state = StateManager(str(tmp_path / "state.json"))
    safety = SafetyEngine()

    req_data = {
        "company_name": "Acme",
        "contact": "Alice",
        "requirement": "Setup instructions",
        "product": "Cloud",
        "priority": "medium",
        "email_type": "Technical Support",
        "needs_solution": True,
    }
    mock_llm = MagicMock()
    mock_llm.extract_requirement.return_value = req_data
    mock_llm.extract_and_classify.return_value = req_data
    mock_llm.generate_solution.return_value = "Setup instructions: go to settings tab."

    mock_retriever = MagicMock()
    mock_retriever.retrieve.return_value = []

    mock_composer = MagicMock()
    mock_composer.generate.return_value = "Hello Alice, go to the settings tab to configure your account."

    # Spy email sender
    mock_sender = MagicMock()
    mock_sender.send_email.return_value = True

    config = {
        "safety": {"auto_send": True},
        "business": {"company_name": "TestCorp"},
    }

    raw_email = {
        "id": "email-dup-001",
        "message_id": "<dup001@example.com>",
        "sender": "alice@example.com",
        "subject": "Setup question",
        "body": "How do I configure my settings?",
    }

    queue.enqueue(raw_email)
    job = queue.fetch_next_job("worker-1")
    assert job is not None

    # First run: email sends successfully
    success = process_single_email(
        raw_email=job["payload"],
        config=config,
        db=db,
        llm_provider=mock_llm,
        retriever=mock_retriever,
        composer=mock_composer,
        sender=mock_sender,
        safety=safety,
        state=state,
        dry_run=False,
        job_queue=queue,
    )
    assert success is True
    assert mock_sender.send_email.call_count == 1
    assert db.is_reply_sent("email-dup-001") is True
    assert queue.is_reply_sent("email-dup-001") is True

    # SIMULATE CRASH: job was never marked done before process killed, requeued on restart
    queue.requeue_in_flight_jobs()
    stats = queue.get_queue_stats()
    assert stats["pending"] == 1

    # Worker on restarted server claims the job again
    restarted_job = queue.fetch_next_job("worker-2")
    assert restarted_job is not None

    # Second run after crash recovery
    success_second = process_single_email(
        raw_email=restarted_job["payload"],
        config=config,
        db=db,
        llm_provider=mock_llm,
        retriever=mock_retriever,
        composer=mock_composer,
        sender=mock_sender,
        safety=safety,
        state=state,
        dry_run=False,
        job_queue=queue,
    )
    assert success_second is True

    # CRITICAL: send_email must NOT be called a second time!
    assert mock_sender.send_email.call_count == 1


def test_shutdown_coordinator_lifo_and_threading():
    """Verify ShutdownCoordinator runs callbacks in LIFO order and handles non-main threads."""
    coordinator = ShutdownCoordinator()
    execution_order = []

    coordinator.register(lambda: execution_order.append("first"), name="first")
    coordinator.register(lambda: execution_order.append("second"), name="second")
    coordinator.register(lambda: execution_order.append("third"), name="third")

    coordinator.trigger_shutdown()

    # Reverse of registration order
    assert execution_order == ["third", "second", "first"]
    assert coordinator.is_shutting_down() is True

    # Non-main thread signal installation returns False safely
    result = []
    def bg_thread():
        c2 = ShutdownCoordinator()
        res = c2.install_signal_handlers()
        result.append(res)

    t = threading.Thread(target=bg_thread)
    t.start()
    t.join()

    assert result[0] is False


def test_dockerignore_prevents_secrets_and_data_leaks():
    """Verify .dockerignore excludes sensitive and unneeded runtime files."""
    project_root = Path(__file__).resolve().parents[2]
    dockerignore_path = project_root / ".dockerignore"
    assert dockerignore_path.exists()

    with open(dockerignore_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "**/.env" in content
    assert "**/.env.*" in content
    assert "data/*.db" in content
    assert "**/*.db" in content
    assert "venv" in content
    assert ".git" in content
    assert "tests" in content
    assert "__pycache__" in content
