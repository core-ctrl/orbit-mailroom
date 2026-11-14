"""Email domain models.

Pydantic v2 models representing emails at each stage of the
ingestion pipeline: raw IMAP data, parsed/cleaned content, and
connection health metadata.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class EmailPriority(str, Enum):
    """Urgency levels assigned during classification."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RawEmail(BaseModel):
    """Unprocessed email as fetched from the IMAP server.

    Attributes:
        message_id: Unique message identifier from the ``Message-ID`` header.
        sender: RFC-5322 ``From`` address.
        recipients: List of ``To`` / ``Cc`` addresses.
        subject: Email subject line.
        body_html: HTML body part, if available.
        body_text: Plain-text body part, if available.
        received_at: Server-side receive timestamp.
        headers: Subset of interesting headers.
        attachments: List of attachment filenames.
        raw_data: The original bytes of the RFC-2822 message.
    """

    message_id: str
    sender: str
    recipients: List[str] = Field(default_factory=list)
    subject: str = ""
    body_html: Optional[str] = None
    body_text: Optional[str] = None
    received_at: datetime
    headers: Dict[str, str] = Field(default_factory=dict)
    attachments: List[str] = Field(default_factory=list)
    raw_data: Optional[bytes] = None

    model_config = {"arbitrary_types_allowed": True}


class EmailMetadata(BaseModel):
    """Derived metadata extracted during parsing.

    Attributes:
        sender_domain: Domain portion of the sender address.
        has_attachments: Whether the email has file attachments.
        word_count: Approximate word count of the text body.
        language: ISO-639-1 language code (default ``"en"``).
        is_automated: Whether the email appears auto-generated.
        content_type: Primary MIME content-type.
    """

    sender_domain: str
    has_attachments: bool = False
    word_count: int = 0
    language: str = "en"
    is_automated: bool = False
    content_type: str = "text/plain"


class ParsedEmail(BaseModel):
    """Cleaned and enriched email ready for classification.

    Attributes:
        message_id: Unique message identifier.
        sender: Sender email address.
        sender_name: Display name of the sender, if available.
        recipients: List of recipient addresses.
        subject: Email subject line.
        body_text: Cleaned plain-text body.
        body_html: Original HTML body, if retained.
        received_at: Server-side receive timestamp.
        is_reply: Whether the email is a reply to a previous thread.
        reply_chain: Ordered list of quoted message IDs.
        attachments: List of attachment filenames.
        metadata: Derived metadata about the email.
    """

    message_id: str
    sender: str
    sender_name: Optional[str] = None
    recipients: List[str] = Field(default_factory=list)
    subject: str = ""
    body_text: str = ""
    body_html: Optional[str] = None
    received_at: datetime
    is_reply: bool = False
    reply_chain: List[str] = Field(default_factory=list)
    attachments: List[str] = Field(default_factory=list)
    metadata: EmailMetadata


class ConnectionStatus(BaseModel):
    """IMAP connection health snapshot.

    Attributes:
        connected: Whether the connection is currently alive.
        server: IMAP server hostname.
        account: Email account used for authentication.
        error: Error description if connection failed.
        last_check: Timestamp of the last health probe.
    """

    connected: bool
    server: str
    account: str
    error: Optional[str] = None
    last_check: datetime
