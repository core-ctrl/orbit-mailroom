"""
Unit tests for email reading and processing (MVP).
"""

import json
import os
import pytest
import tempfile

from src.email_parser.email_reader import EmailReader
from src.email_parser.email_processor import EmailProcessor, Email


SAMPLE_EMAILS = [
    {
        "id": "test-001",
        "sender": "Alice <alice@acme.com>",
        "subject": "Acme Cloud API question",
        "body": "We need help configuring Acme Cloud API for our project.",
        "received_at": "2025-06-10T09:00:00",
    },
    {
        "id": "test-002",
        "sender": "Bob <bob@corp.com>",
        "subject": "",  # Invalid: empty subject
        "body": "Some content",
    },
    {
        "id": "test-003",
        "sender": "Carol <carol@xyz.com>",
        "subject": "Runtime question",
        "body": "",  # Invalid: empty body
    },
]


class TestEmailReader:
    def test_reads_valid_json(self, tmp_path):
        emails_file = tmp_path / "emails.json"
        emails_file.write_text(json.dumps(SAMPLE_EMAILS), encoding="utf-8")

        reader = EmailReader(str(emails_file))
        result = reader.read_emails()

        assert isinstance(result, list)
        assert len(result) == 3

    def test_raises_on_missing_file(self, tmp_path):
        reader = EmailReader(str(tmp_path / "nonexistent.json"))
        with pytest.raises(FileNotFoundError):
            reader.read_emails()

    def test_raises_on_invalid_json_format(self, tmp_path):
        emails_file = tmp_path / "emails.json"
        emails_file.write_text('{"not": "a list"}', encoding="utf-8")

        reader = EmailReader(str(emails_file))
        with pytest.raises(ValueError):
            reader.read_emails()


class TestEmailProcessor:
    def setup_method(self):
        self.processor = EmailProcessor()

    def test_processes_valid_email(self):
        raw = SAMPLE_EMAILS[0]
        email = self.processor.process(raw)

        assert email is not None
        assert isinstance(email, Email)
        assert email.id == "test-001"
        assert email.sender == "Alice <alice@acme.com>"
        assert email.subject == "Acme Cloud API question"
        assert "Acme Cloud API" in email.body

    def test_rejects_empty_subject(self):
        raw = SAMPLE_EMAILS[1]
        result = self.processor.process(raw)
        assert result is None

    def test_rejects_empty_body(self):
        raw = SAMPLE_EMAILS[2]
        result = self.processor.process(raw)
        assert result is None

    def test_handles_missing_id_gracefully(self):
        raw = {"sender": "x@y.com", "subject": "Test", "body": "Hello"}
        email = self.processor.process(raw)
        assert email is not None
        assert email.id == "unknown"

    def test_alternate_field_names(self):
        raw = {
            "message_id": "msg-abc",
            "from": "sender@example.com",
            "subject": "Test subject",
            "body_text": "This is the body.",
        }
        email = self.processor.process(raw)
        assert email is not None
        assert email.id == "msg-abc"
        assert email.body == "This is the body."
