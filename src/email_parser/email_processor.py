"""
Email processor for the AI Support Email Analysis System (MVP).

Converts a raw email dict (from JSON) into a simple Email object.
Includes basic validation (non-empty subject/body) previously
handled by the now-deleted email_validator.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class Email:
    """A processed, structured email ready for LLM analysis.

    Attributes:
        id: Unique identifier for the email.
        sender: Sender address/name string.
        subject: Email subject line.
        body: Cleaned plain-text body.
        received_at: Timestamp (best-effort from raw data or now).
    """
    id: str
    sender: str
    subject: str
    body: str
    received_at: datetime


class EmailProcessor:
    """Converts raw email dicts into structured Email objects.

    Also performs lightweight validation (non-empty subject & body).
    """

    def process(self, raw: Dict[str, Any]) -> Optional[Email]:
        """Process a raw email dict into an Email object.

        Args:
            raw: Dict with keys: id/message_id, sender/from, subject, body.

        Returns:
            Email object if valid, or None if the email fails basic validation.
        """
        email_id = (
            raw.get("id")
            or raw.get("message_id")
            or raw.get("email_id")
            or "unknown"
        )

        sender = (
            raw.get("sender")
            or raw.get("from")
            or raw.get("from_address")
            or ""
        )

        subject = raw.get("subject", "").strip()
        body = (
            raw.get("body")
            or raw.get("body_text")
            or raw.get("content")
            or ""
        ).strip()

        # Basic validation
        if not subject:
            logger.warning("Email %s has no subject — skipping", email_id)
            return None
        if not body:
            logger.warning("Email %s has empty body — skipping", email_id)
            return None

        # Parse received_at if available
        received_at = datetime.now()
        if "received_at" in raw:
            try:
                received_at = datetime.fromisoformat(str(raw["received_at"]))
            except (ValueError, TypeError):
                pass

        email = Email(
            id=str(email_id),
            sender=sender,
            subject=subject,
            body=body,
            received_at=received_at,
        )

        logger.debug(
            "Processed email: id=%s sender=%s subject=%s",
            email.id, email.sender[:50], email.subject[:60],
        )
        return email
