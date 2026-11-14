import pytest
from src.llm.factory import get_llm_provider
from src.llm.mock_provider import MockLLMProvider
from src.llm.openai_provider import OpenAICompatibleProvider
from src.llm.ollama_client import OllamaClient

from src.email_parser.factory import get_email_source
from src.email_parser.email_reader import EmailReader

from src.response.factory import get_email_sender
from src.response.draft_sender import DraftOnlyEmailSender
from src.response.email_sender import EmailSender


def test_llm_factory_returns_mock_provider():
    provider = get_llm_provider({"provider": "mock"})
    assert isinstance(provider, MockLLMProvider)
    assert provider.test_connection() is True


def test_llm_factory_returns_openai_provider():
    provider = get_llm_provider({"provider": "openai", "api_key": "test-key"})
    assert isinstance(provider, OpenAICompatibleProvider)


def test_llm_factory_returns_ollama_provider():
    provider = get_llm_provider({"provider": "ollama", "base_url": "http://localhost:11434"})
    assert isinstance(provider, OllamaClient)


def test_email_source_factory_json():
    source = get_email_source({"source": "json", "json_path": "data/sample_emails.json"})
    assert isinstance(source, EmailReader)


def test_email_sender_factory_safe_by_default():
    # When auto_send is False, DraftOnlyEmailSender is returned
    sender = get_email_sender({"smtp_server": "smtp.gmail.com"}, {"auto_send": False})
    assert isinstance(sender, DraftOnlyEmailSender)
    assert sender.test_connection() is True


def test_email_sender_factory_opt_in():
    # When auto_send is True, real EmailSender is returned
    sender = get_email_sender({"smtp_server": "smtp.gmail.com", "username": "a", "password": "b"}, {"auto_send": True})
    assert isinstance(sender, EmailSender)

