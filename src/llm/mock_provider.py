"""
Mock LLM Provider for offline dry runs and test suites.
"""

from __future__ import annotations
from typing import Any, Dict
from src.llm.base import BaseLLMProvider


class MockLLMProvider(BaseLLMProvider):
    """Deterministic, zero-dependency LLM provider for tests and dry-runs."""

    def __init__(self, config: Dict[str, Any] | None = None) -> None:
        self.config = config or {}

    def extract_requirement(self, email: Any) -> Dict[str, Any]:
        subject = getattr(email, "subject", "")
        body = getattr(email, "body", "")
        
        email_type = "Technical Issue"
        if "sales" in subject.lower() or "price" in body.lower() or "plan" in body.lower():
            email_type = "Sales Inquiry"
        elif "bill" in subject.lower() or "invoice" in body.lower():
            email_type = "Billing"
        elif "junk" in subject.lower() or "promo" in body.lower():
            email_type = "Junk / Spam"

        needs_sol = email_type not in ("Junk / Spam", "Promotional")
        return {
            "company_name": "Acme Partner Corp",
            "contact": getattr(email, "sender", "Customer").split("<")[0].strip() or "Customer",
            "requirement": f"Support requested regarding: {subject}",
            "product": "Acme Cloud Platform",
            "priority": "medium",
            "email_type": email_type,
            "needs_solution": needs_sol,
        }

    def generate_solution(self, extracted: Dict[str, Any], context: str) -> str:
        req = extracted.get("requirement", "")
        return (
            f"Based on our reference documentation, here are the recommended steps for {req}: "
            "1. Verify system authentication credentials in dashboard settings. "
            "2. Confirm outbound firewall access to required endpoints. "
            "3. If issues persist, contact our tier-2 support team."
        )

    def test_connection(self) -> bool:
        return True

