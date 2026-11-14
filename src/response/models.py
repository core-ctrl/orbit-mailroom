"""Response-generation domain models.

Pydantic v2 models for draft email responses, tone selection,
and generation metadata.
"""

from __future__ import annotations

from enum import Enum
from typing import List

from pydantic import BaseModel, Field


class ToneType(str, Enum):
    """Supported email response tone presets."""

    FORMAL = "formal"
    FRIENDLY = "friendly"
    URGENT = "urgent"
    EMPATHETIC = "empathetic"


class DraftEmail(BaseModel):
    """A generated draft email response.

    Attributes:
        to: Recipient email address.
        subject: Response subject line.
        body: Full response body text.
        cc: Optional CC addresses.
        template_used: Name of the template applied, if any.
        tone: Tone preset used for generation.
        personalization_applied: Whether customer-specific details
            were injected.
        recommendations: Suggested follow-up actions for the agent.
        confidence_score: Model confidence in the response quality.
    """

    to: str
    subject: str
    body: str
    cc: List[str] = Field(default_factory=list)
    template_used: str = ""
    tone: str = "formal"
    personalization_applied: bool = False
    recommendations: List[str] = Field(default_factory=list)
    confidence_score: float = 0.0
