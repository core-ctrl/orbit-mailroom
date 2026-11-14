"""
Base interface for Email Sources in Open Support Desk.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseEmailSource(ABC):
    """Abstract base class for all email input sources."""

    @abstractmethod
    def read_emails(self) -> List[Dict[str, Any]]:
        """Fetch or read raw emails.

        Returns:
            List of email dictionaries (id, sender, subject, body, etc.).
        """
        pass

    @abstractmethod
    def test_connection(self) -> bool:
        """Test if the email source is reachable.

        Returns:
            True if healthy, False otherwise.
        """
        pass

