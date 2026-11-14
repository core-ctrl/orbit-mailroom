"""
Base interface for AI / LLM Providers in Open Support Desk.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any, Dict


class BaseLLMProvider(ABC):
    """Abstract base class for all LLM providers."""

    @abstractmethod
    def extract_requirement(self, email: Any) -> Dict[str, Any]:
        """Extract structured information from an incoming email.

        Args:
            email: Processed Email object with subject, body, sender.

        Returns:
            Dict containing: company_name, contact, requirement, product, priority, email_type.
        """
        pass

    @abstractmethod
    def generate_solution(self, extracted: Dict[str, Any], context: str) -> str:
        """Generate a contextual solution recommendation based on retrieved docs/catalog.

        Args:
            extracted: Dict returned by extract_requirement.
            context: Retrieved reference text (from RAG or Catalog).

        Returns:
            Solution recommendation string.
        """
        pass

    @abstractmethod
    def test_connection(self) -> bool:
        """Test if the AI provider endpoint and model are reachable.

        Returns:
            True if healthy, False otherwise.
        """
        pass

