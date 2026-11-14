from unittest.mock import MagicMock
import pytest
from src.llm.ollama_client import OllamaClient
from src.utils.exceptions import LLMParseError


def test_ollama_client_parses_merged_extraction_with_needs_solution():
    client = OllamaClient({"base_url": "http://localhost:11434"})
    
    mock_email = type("MockEmail", (), {
        "subject": "Interested in Professional Plan",
        "body": "Could you provide pricing for 20 seats?",
    })()

    # Mock _generate to return valid JSON with needs_solution: True
    client._generate = MagicMock(return_value="""{
        "company_name": "Innovate",
        "contact": "Alex",
        "requirement": "Pricing for 20 seats",
        "product": "Professional Plan",
        "priority": "medium",
        "email_type": "Sales Inquiry",
        "needs_solution": true
    }""")

    res = client.extract_requirement(mock_email)
    assert res["email_type"] == "Sales Inquiry"
    assert res["needs_solution"] is True


def test_ollama_client_auto_retries_and_falls_back_on_malformed_json():
    client = OllamaClient({"base_url": "http://localhost:11434"})
    mock_email = type("MockEmail", (), {
        "subject": "Test Subject",
        "body": "Test Body",
    })()

    # Both initial call and retry return broken non-JSON text
    client._generate = MagicMock(side_effect=["Not JSON at all", "Still broken"])

    res = client.extract_requirement(mock_email)
    # Must not crash! Must trigger fallback flow
    assert res["email_type"] == "Other"
    assert client.fallback_count == 1

