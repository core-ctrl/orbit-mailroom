"""
Email processor for Open Support Desk.

Converts a raw email dict (from JSON or IMAP) into a structured Email object.
Parses RFC-5322 threading headers (Message-ID, In-Reply-To, References, Thread-Index)
and links incoming follow-up emails to existing conversation threads.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional

from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class Email:
    """A processed, structured email ready for LLM analysis and thread tracking.

    Attributes:
        id: Unique identifier for the email.
        sender: Sender address/name string.
        subject: Email subject line.
        body: Cleaned plain-text body.
        received_at: Timestamp.
        message_id: RFC Message-ID header value.
        in_reply_to: RFC In-Reply-To header value.
        references_header: RFC References header value.
        thread_index: MS Thread-Index header value if available.
        thread_id: Thread conversation identifier linking follow-up messages.
        recipient: Recipient address.
    """
    id: str
    sender: str
    subject: str
    body: str
    received_at: datetime
    message_id: str = ""
    in_reply_to: str = ""
    references_header: str = ""
    thread_index: str = ""
    thread_id: str = ""
    recipient: str = ""


class EmailProcessor:
    """Converts raw email dicts into structured Email objects with thread linkage."""

    def process(self, raw: Dict[str, Any], db: Optional[Any] = None) -> Optional[Email]:
        """Process a raw email dict into an Email object.

        Args:
            raw: Dict with keys: id/message_id, sender/from, subject, body, headers.
            db: Optional DatabaseManager instance to perform parent thread matching.

        Returns:
            Email object if valid, or None if validation fails.
        """
        email_id = str(
            raw.get("id")
            or raw.get("message_id")
            or raw.get("email_id")
            or "unknown"
        )

        sender = str(
            raw.get("sender")
            or raw.get("from")
            or raw.get("from_address")
            or ""
        )

        recipient = str(raw.get("recipient") or raw.get("to") or "")
        subject = str(raw.get("subject", "")).strip()
        body = str(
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

        # Headers extraction (case-insensitive fallback)
        headers = raw.get("headers", {}) if isinstance(raw.get("headers"), dict) else {}
        message_id = str(
            raw.get("message_id")
            or headers.get("Message-ID")
            or headers.get("message-id")
            or email_id
        ).strip()

        in_reply_to = str(
            raw.get("in_reply_to")
            or headers.get("In-Reply-To")
            or headers.get("in-reply-to")
            or ""
        ).strip()

        references = str(
            raw.get("references")
            or raw.get("references_header")
            or headers.get("References")
            or headers.get("references")
            or ""
        ).strip()

        thread_index = str(
            raw.get("thread_index")
            or headers.get("Thread-Index")
            or headers.get("thread-index")
            or ""
        ).strip()

        # Thread resolution: Link to parent thread if possible
        thread_id = ""
        if db is not None:
            parent_thread = db.find_parent_thread(
                message_id=message_id,
                in_reply_to=in_reply_to,
                references=references,
                subject=subject,
                sender=sender,
            )
            if parent_thread:
                thread_id = parent_thread
                logger.info("Email %s matched existing conversation thread: %s", email_id, thread_id)

        if not thread_id:
            # New thread initiated
            thread_id = raw.get("thread_id") or message_id or email_id

        # Parse timestamp
        received_at = datetime.now()
        if "received_at" in raw:
            try:
                received_at = datetime.fromisoformat(str(raw["received_at"]))
            except (ValueError, TypeError):
                pass

        email = Email(
            id=email_id,
            sender=sender,
            subject=subject,
            body=body,
            received_at=received_at,
            message_id=message_id,
            in_reply_to=in_reply_to,
            references_header=references,
            thread_index=thread_index,
            thread_id=thread_id,
            recipient=recipient,
        )

        logger.debug(
            "Processed email: id=%s sender=%s subject=%s thread_id=%s",
            email.id, email.sender[:40], email.subject[:50], email.thread_id,
        )
        return email
