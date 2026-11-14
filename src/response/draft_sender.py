"""
Draft-only Email Sender (Safe Default / No external network calls).
"""

from __future__ import annotations
from src.response.base import BaseEmailSender
from src.utils.logger import get_logger

logger = get_logger(__name__)


class DraftOnlyEmailSender(BaseEmailSender):
    """Safely stores emails as drafts without dispatching them externally."""

    def send_email(
        self,
        to_address: str,
        subject: str,
        body: str,
        in_reply_to: str | None = None,
        references: str | None = None,
    ) -> bool:
        logger.info(
            "[DRAFT ONLY MODE] Email created for %s | Subject: %s | In-Reply-To: %s (Not dispatched)",
            to_address, subject, in_reply_to or "None"
        )
        return True

    def test_connection(self) -> bool:
        return True

