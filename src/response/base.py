"""
Base interface for Email Senders in Open Support Desk.
"""

from __future__ import annotations
from abc import ABC, abstractmethod


class BaseEmailSender(ABC):
    """Abstract base class for email dispatchers."""

    @abstractmethod
    def send_email(
        self,
        to_address: str,
        subject: str,
        body: str,
        in_reply_to: str | None = None,
        references: str | None = None,
    ) -> bool:
        """Send an email to a recipient with thread preservation headers.

        Returns:
            True if sent successfully, False otherwise.
        """
        pass

    @abstractmethod
    def test_connection(self) -> bool:
        """Test SMTP server connection / credentials.

        Returns:
            True if healthy, False otherwise.
        """
        pass

