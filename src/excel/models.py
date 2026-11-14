"""Excel output domain models.

Pydantic v2 models for the flattened email records written to Excel
and the aggregated statistics displayed on the summary sheet.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

from pydantic import BaseModel, Field


class EmailRecord(BaseModel):
    """Flat record representing one processed email in the Excel sheet.

    Attributes:
        id: Auto-increment row ID (set by the writer, not the caller).
        email_id: Unique email message identifier.
        sender: Sender email address.
        subject: Email subject line.
        received_at: Original receive timestamp.
        classification: Assigned category label.
        priority: Urgency level.
        product: Product mentioned, if any.
        sentiment: Sentiment polarity.
        summary: One-sentence summary.
        response_generated: Whether a draft response was created.
        processing_time_ms: End-to-end processing duration.
        processed_at: Timestamp when processing completed.
        status: Final processing status.
    """

    id: Optional[int] = None
    email_id: str
    sender: str
    subject: str
    received_at: datetime
    classification: str
    priority: str = "medium"
    product: Optional[str] = None
    sentiment: str = "neutral"
    summary: str = ""
    response_generated: bool = False
    processing_time_ms: int = 0
    processed_at: datetime = Field(default_factory=datetime.now)
    status: str = "processed"


class Statistics(BaseModel):
    """Aggregated statistics for the Excel summary sheet.

    Attributes:
        total_emails: Total number of processed emails.
        by_category: Count per classification category.
        by_priority: Count per priority level.
        by_product: Count per product name.
        avg_processing_time_ms: Mean processing time.
        date_range_start: Earliest email receive date.
        date_range_end: Latest email receive date.
    """

    total_emails: int = 0
    by_category: Dict[str, int] = Field(default_factory=dict)
    by_priority: Dict[str, int] = Field(default_factory=dict)
    by_product: Dict[str, int] = Field(default_factory=dict)
    avg_processing_time_ms: float = 0.0
    date_range_start: Optional[datetime] = None
    date_range_end: Optional[datetime] = None
