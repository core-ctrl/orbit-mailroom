"""LLM domain models.

Pydantic v2 models for classification results, entity extraction,
and Ollama health / model metadata.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class EmailCategory(str, Enum):
    """Canonical email classification categories."""

    TECHNICAL_SUPPORT = "Technical Support"
    PRODUCT_INQUIRY = "Product Inquiry"
    COMPLAINT = "Complaint"
    BILLING = "Billing"
    FEATURE_REQUEST = "Feature Request"
    GENERAL = "General"
    SPAM = "Spam"
    OTHER = "Other"


class SentimentType(str, Enum):
    """Sentiment polarity labels."""

    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class ClassificationResult(BaseModel):
    """Structured output of the email classification prompt.

    Attributes:
        category: Primary category label.
        confidence: Model confidence in ``[0, 1]``.
        subcategory: Optional finer-grained category.
        keywords: Salient keywords extracted from the email.
        product: Product name mentioned, if any.
        priority: Urgency level string.
        sentiment: Sentiment polarity string.
        summary: One-sentence summary of the email.
    """

    category: str
    confidence: float = Field(ge=0.0, le=1.0)
    subcategory: Optional[str] = None
    keywords: List[str] = Field(default_factory=list)
    product: Optional[str] = None
    priority: str = "medium"
    sentiment: str = "neutral"
    summary: str = ""


class ExtractionResult(BaseModel):
    """Structured entity / detail extraction from the email body.

    Attributes:
        product_name: Product referenced in the email.
        issue_description: Free-text description of the reported issue.
        steps_taken: Steps the customer has already attempted.
        error_messages: Error messages or codes quoted.
        urgency_level: Derived urgency level.
    """

    product_name: Optional[str] = None
    issue_description: str = ""
    steps_taken: List[str] = Field(default_factory=list)
    error_messages: List[str] = Field(default_factory=list)
    urgency_level: str = "medium"


class HealthStatus(BaseModel):
    """Ollama service health probe result.

    Attributes:
        is_healthy: Whether the service responded successfully.
        model_name: Name of the loaded model, if available.
        error_message: Error description on probe failure.
        response_time_ms: Round-trip latency in milliseconds.
    """

    is_healthy: bool
    model_name: Optional[str] = None
    error_message: Optional[str] = None
    response_time_ms: Optional[float] = None


class ModelInfo(BaseModel):
    """Metadata about an Ollama model.

    Attributes:
        name: Model identifier (e.g. ``"llama3"``).
        size: Human-readable size string.
        quantization: Quantization scheme, if applicable.
        family: Model family or architecture.
    """

    name: str
    size: str
    quantization: Optional[str] = None
    family: Optional[str] = None
