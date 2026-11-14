"""
Unit tests for Step 7: LLM Provider Concurrency Controls and Rate-Limit Backoff Retries.
"""

import threading
import time
from unittest.mock import MagicMock, patch
import pytest

from src.llm.openai_provider import OpenAICompatibleProvider
from src.llm.ollama_client import OllamaClient
from src.utils.health_check import run_health_checks


def test_openai_provider_handles_rate_limit_429_backoff():
    config = {
        "provider": "openai",
        "base_url": "https://api.openai.com/v1",
        "api_key": "sk-test",
        "model": "gpt-4o-mini",
        "retry_attempts": 3,
        "retry_delay": 0.05,
        "retry_backoff": 1.5,
        "max_concurrent_calls": 3,
    }
    provider = OpenAICompatibleProvider(config)

    # Mock requests.post: 1st call returns 429, 2nd call returns 200 with valid completion
    mock_resp_429 = MagicMock()
    mock_resp_429.status_code = 429
    mock_resp_429.headers = {"Retry-After": "0.05"}

    mock_resp_200 = MagicMock()
    mock_resp_200.status_code = 200
    mock_resp_200.json.return_value = {
        "choices": [
            {"message": {"content": '{"requirement": "Help with API", "email_type": "Technical Issue"}'}}
        ]
    }

    dummy_email = type("MockEmail", (), {"subject": "Help", "body": "Need API assistance", "sender": "user@test.com"})()

    with patch("requests.post", side_effect=[mock_resp_429, mock_resp_200]) as mock_post:
        result = provider.extract_requirement(dummy_email)
        assert mock_post.call_count == 2
        assert result["requirement"] == "Help with API"


def test_ollama_concurrency_semaphore_and_small_model_warning(caplog):
    config = {
        "base_url": "http://localhost:11434",
        "model": "llama3.2:1b",
        "max_concurrent_calls": 2,
    }
    with patch("requests.Session"):
        client = OllamaClient(config)
        assert client.max_concurrent_calls == 2
        assert client._semaphore._value == 2
        # Check that small model warning was logged
        assert any("fewer than 7B parameters" in r.message for r in caplog.records)


def test_health_checks_diagnostics_report(tmp_path):
    config_file = tmp_path / "diag_config.yaml"
    config_file.write_text("""
app:
  name: "Open Support Desk"
business:
  name: "Acme"
safety:
  auto_send: false
email:
  source: "json"
  json_path: "data/sample_emails.json"
ai:
  provider: "mock"
  model: "mock-v1"
  max_concurrent_calls: 4
output:
  database_path: ":memory:"
  excel_path: "data/tracking.xlsx"
chroma:
  persist_directory: "data/chroma_db"
  docs_directory: "data/docs"
""", encoding="utf-8")

    results = run_health_checks(str(config_file))
    assert results["AI Provider"] is True
    assert results["Email Sender"] is True
