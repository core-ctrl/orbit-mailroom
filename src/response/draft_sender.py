"""
Draft-only Email Sender (Safe Default / No external network calls).
"""

from __future__ import annotations
from src.response.base import BaseEmailSender
from src.utils.logger import get_logger

logger = get_logger(__name__)


class DraftOnlyEmailSender(BaseEmailSender):
    """Safely stores emails as drafts without dispatching them externally."""

    def send_email(self, to_address: str, subject: str, body: str) -> bool:
        logger.info("[DRAFT ONLY MODE] Email created for %s | Subject: %s (Not dispatched)", to_address, subject)
        return True

    def test_connection(self) -> bool:
        return True
