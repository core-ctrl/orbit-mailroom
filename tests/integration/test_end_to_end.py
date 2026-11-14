import pytest
from unittest.mock import MagicMock, patch
from src.main import run_pipeline

@patch('src.main.get_email_sender')
@patch('src.main.Retriever')
@patch('src.main.KnowledgeBase')
@patch('src.main.get_llm_provider')
@patch('src.main.get_email_source')
def test_pipeline_dry_run_executes(
    mock_get_email_source,
    mock_get_llm_provider,
    mock_kb,
    mock_retriever,
    mock_get_email_sender,
    tmp_path
):
    """Verify that the end-to-end pipeline processes an email safely in draft mode."""
    # Setup mock email source
    mock_source_inst = MagicMock()
    mock_source_inst.read_emails.return_value = [
        {
            "id": "test-mock-001",
            "sender": "John <john@test.com>",
            "subject": "Need help with API gateway",
            "body": "I am facing authentication errors with API tokens.",
            "received_at": "2026-06-10T10:00:00"
        }
    ]
    mock_get_email_source.return_value = mock_source_inst

    # Setup mock LLM provider
    mock_llm_inst = MagicMock()
    mock_llm_inst.extract_requirement.return_value = {
        "company_name": "Test Co",
        "contact": "John",
        "requirement": "API token auth failure",
        "product": "API Gateway",
        "priority": "high",
        "email_type": "Technical Issue"
    }
    mock_llm_inst.generate_solution.return_value = "Check that the Bearer token is not expired."
    mock_get_llm_provider.return_value = mock_llm_inst

    # Setup mock RAG
    mock_retriever_inst = mock_retriever.return_value
    mock_retriever_inst.search.return_value = ["API Gateway bearer tokens expire after 30 days."]

    # Setup mock email sender
    mock_sender_inst = MagicMock()
    mock_get_email_sender.return_value = mock_sender_inst

    # Pipeline should complete without error
    run_pipeline("config/config.yaml", dry_run=True)

    # In dry run mode, email sender should not dispatch
    assert mock_sender_inst.send_email.call_count == 0
