"""
Unit tests for Step 6: Email Ingestion (IDLE, persistent connection, webhooks)
and Sending Rate Limiting / Daily Send Cap.
"""

import json
import time
from unittest.mock import MagicMock, patch
import pytest

from src.email_parser.imap_reader import ImapEmailReader
from src.response.email_sender import EmailSender
from src.queue.job_queue import JobQueue
from src.web.server import DashboardHandler


def test_email_sender_rate_limit_and_daily_cap():
    email_cfg = {
        "smtp_server": "smtp.example.com",
        "smtp_port": 587,
        "username": "support@example.com",
        "password": "secretpassword",
        "min_send_interval_s": 0.1,  # 100ms for fast test
    }
    safety_cfg = {
        "auto_send": True,
        "max_daily_sends": 2,  # Cap at 2 sends
    }

    sender = EmailSender(email_cfg, safety_config=safety_cfg)

    with patch("smtplib.SMTP") as mock_smtp_cls:
        mock_instance = MagicMock()
        mock_smtp_cls.return_value.__enter__.return_value = mock_instance

        # First send
        t0 = time.time()
        assert sender.send_email("user1@example.com", "Subject 1", "Body 1") is True
        
        # Second send immediately -> should be throttled by min_send_interval_s (0.1s)
        assert sender.send_email("user2@example.com", "Subject 2", "Body 2") is True
        elapsed = time.time() - t0
        assert elapsed >= 0.08  # Tolerant check for 0.1s spacing

        stats = sender.get_send_stats()
        assert stats["daily_sends_count"] == 2

        # Third send -> exceeds max_daily_sends (2), should be blocked by circuit breaker
        assert sender.send_email("user3@example.com", "Subject 3", "Body 3") is False
        assert sender.get_send_stats()["daily_sends_count"] == 2


def test_imap_reader_persistent_connection_and_idle_detection():
    config = {
        "imap_server": "imap.example.com",
        "imap_port": 993,
        "username": "support@example.com",
        "password": "secretpassword",
    }

    reader = ImapEmailReader(config)

    with patch("imaplib.IMAP4_SSL") as mock_imap_cls:
        mock_imap = MagicMock()
        mock_imap.noop.return_value = ("OK", [b"NOOP completed"])
        mock_imap.capability.return_value = ("OK", [b"IMAP4rev1 IDLE NAMESPACE"])
        mock_imap_cls.return_value = mock_imap

        # Connect
        conn1 = reader.connect()
        assert conn1 is mock_imap

        # Subsequent connect should reuse existing connection if NOOP succeeds
        conn2 = reader.connect()
        assert conn2 is mock_imap
        assert mock_imap_cls.call_count == 1  # Reused connection, not reconnected

        # Check IDLE capability
        assert reader.supports_idle() is True


def test_webhook_endpoint_enqueues_email(tmp_path):
    db_path = str(tmp_path / "webhook_queue.db")
    queue = JobQueue(db_path)
    DashboardHandler.queue = queue

    handler = DashboardHandler.__new__(DashboardHandler)
    handler.path = "/api/webhook/email"
    handler.queue = queue

    webhook_payload = {
        "from": "customer@acme.com",
        "subject": "Need Help With Billing",
        "stripped-text": "Please refund my subscription charge.",
        "id": "webhook-test-101",
    }
    body_bytes = json.dumps(webhook_payload).encode("utf-8")

    handler.headers = {"Content-Length": str(len(body_bytes))}
    from io import BytesIO
    handler.rfile = BytesIO(body_bytes)
    handler.wfile = BytesIO()

    # Capture status code
    status_codes = []
    handler.send_response = lambda code: status_codes.append(code)
    handler.send_header = lambda k, v: None
    handler.end_headers = lambda: None

    handler.do_POST()

    assert status_codes[0] == 200
    resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
    assert resp_data["status"] == "enqueued"
    assert resp_data["email_id"] == "webhook-test-101"

    # Verify queue has the job
    stats = queue.get_queue_stats()
    assert stats["pending"] == 1

