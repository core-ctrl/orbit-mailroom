"""
Unit tests for Step 1: Container Image, Healthcheck (/healthz), and Graceful Shutdown.
"""

import json
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from src.queue.job_queue import JobQueue
from src.queue.worker_pool import WorkerPool
from src.web.server import DashboardHandler


def test_healthz_endpoint_returns_clean_status(tmp_path):
    """Verify /healthz reports component health without exposing secrets."""
    db_path = str(tmp_path / "health_test.db")
    queue = JobQueue(db_path)
    
    mock_db = MagicMock()
    mock_db.get_stats.return_value = {"total_tickets": 10}

    DashboardHandler.db = mock_db
    DashboardHandler.queue = queue
    DashboardHandler.config = {
        "app": {"name": "Orbit Mailroom", "version": "1.1.0"},
        "ai": {"provider": "ollama", "model": "llama3.2:1b", "api_key": "supersecretkey123"},
        "email": {"username": "support@example.com", "password": "supersecretemailpassword"},
        "safety": {"auto_send": False},
    }

    handler = DashboardHandler.__new__(DashboardHandler)
    handler.path = "/healthz"
    handler.db = mock_db
    handler.queue = queue
    handler.config = DashboardHandler.config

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


def test_job_queue_requeue_in_flight_jobs(tmp_path):
    """Verify that in-flight 'processing' jobs are safely requeued to 'pending' on shutdown."""
    db_path = str(tmp_path / "requeue_test.db")
    queue = JobQueue(db_path)

    raw_email = {"id": "requeue-001", "subject": "Urgent Problem", "body": "Need assistance"}
    queue.enqueue(raw_email)

    # Worker claims job -> becomes 'processing'
    job = queue.fetch_next_job("worker-sigterm-1")
    assert job is not None
    assert queue.get_queue_stats()["processing"] == 1
    assert queue.get_queue_stats()["pending"] == 0

    # Simulate graceful shutdown / SIGTERM
    requeued = queue.requeue_in_flight_jobs()
    assert requeued == 1

    # Job is now pending again, ready to be picked up after restart
    stats = queue.get_queue_stats()
    assert stats["processing"] == 0
    assert stats["pending"] == 1

    # Next worker can claim it cleanly
    job2 = queue.fetch_next_job("worker-restarted-1")
    assert job2 is not None
    assert job2["email_id"] == "requeue-001"


def test_dockerignore_prevents_secrets_and_data_leaks():
    """Verify .dockerignore excludes sensitive and unneeded runtime files."""
    project_root = Path(__file__).resolve().parents[2]
    dockerignore_path = project_root / ".dockerignore"
    assert dockerignore_path.exists()

    with open(dockerignore_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert ".env" in content
    assert "data/*.db" in content
    assert "venv" in content
    assert ".git" in content
    assert "tests" in content
    assert "__pycache__" in content
