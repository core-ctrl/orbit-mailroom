"""LLM response parser for the AI Support Email Analysis System.

Parses raw LLM text output into structured Pydantic models.  Employs a
two-stage strategy: attempt strict JSON parsing first, then fall back to
regex-based extraction for resilient handling of malformed responses.

Usage::

    parser = ResponseParser()
    classification = parser.parse_classification(raw_llm_output)
    extraction = parser.parse_extraction(raw_llm_output)
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from src.llm.models import (
    ClassificationResult,
    EmailCategory,
    ExtractionResult,
    SentimentType,
)
from src.utils.exceptions import LLMParseError
from src.utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Regex helpers for fallback extraction
# ---------------------------------------------------------------------------
_JSON_BLOCK_PATTERN: re.Pattern[str] = re.compile(
    r"```(?:json)?\s*\n?(.*?)\n?\s*```",
    re.DOTALL,
)
_BARE_JSON_PATTERN: re.Pattern[str] = re.compile(
    r"(\{.*\})",
    re.DOTALL,
)

# Category alias mapping (case-insensitive) to canonical enum values.
_CATEGORY_ALIASES: Dict[str, str] = {
    "technical support": "Technical Support",
    "tech support": "Technical Support",
    "product inquiry": "Product Inquiry",
    "product enquiry": "Product Inquiry",
    "complaint": "Complaint",
    "billing": "Billing",
    "feature request": "Feature Request",
    "general": "General",
    "spam": "Spam",
    "other": "Other",
}

_SENTIMENT_ALIASES: Dict[str, str] = {
    "positive": "positive",
    "neutral": "neutral",
    "negative": "negative",
    "mixed": "neutral",
}

_PRIORITY_VALUES: set[str] = {"low", "medium", "high", "critical"}
_URGENCY_VALUES: set[str] = {"low", "medium", "high", "critical"}


class ResponseParser:
    """Parses raw LLM responses into structured domain models.

    The parser is stateless and safe to share across threads.
    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse_classification(self, raw_response: str) -> ClassificationResult:
        """Parse a classification response from the LLM.

        Strategy:
        1. Attempt JSON extraction and parsing.
        2. Validate and normalise fields.
        3. On failure, attempt regex-based fallback.
        4. Return ``ClassificationResult`` with sensible defaults for any
           missing fields.

        Args:
            raw_response: The raw text output from the LLM.

        Returns:
            A validated ``ClassificationResult``.

        Raises:
            LLMParseError: If the response cannot be parsed at all.
        """
        logger.debug("Parsing classification response (len=%d)", len(raw_response))

        data: Optional[Dict[str, Any]] = self._extract_json(raw_response)

        if data is not None:
            try:
                validated = self._validate_classification(data)
                result = ClassificationResult(**validated)
                logger.info(
                    "Parsed classification: category=%s confidence=%.2f",
                    result.category,
                    result.confidence,
                )
                return result
            except Exception as exc:
                logger.warning(
                    "JSON parsed but validation failed, trying fallback: %s",
                    exc,
                )

        # Fallback: regex-based extraction.
        try:
            fallback_data = self._fallback_classify(raw_response)
            validated = self._validate_classification(fallback_data)
            result = ClassificationResult(**validated)
            logger.info(
                "Parsed classification via fallback: category=%s",
                result.category,
            )
            return result
        except Exception as exc:
            raise LLMParseError(
                f"Failed to parse classification response: {exc}"
            ) from exc

    def parse_extraction(self, raw_response: str) -> ExtractionResult:
        """Parse an extraction response from the LLM.

        Same two-stage strategy as :meth:`parse_classification`.

        Args:
            raw_response: The raw text output from the LLM.

        Returns:
            A validated ``ExtractionResult``.

        Raises:
            LLMParseError: If the response cannot be parsed.
        """
        logger.debug("Parsing extraction response (len=%d)", len(raw_response))

        data: Optional[Dict[str, Any]] = self._extract_json(raw_response)

        if data is not None:
            try:
                validated = self._validate_extraction(data)
                result = ExtractionResult(**validated)
                logger.info("Parsed extraction successfully")
                return result
            except Exception as exc:
                logger.warning(
                    "JSON parsed but extraction validation failed: %s", exc
                )

        # Fallback.
        try:
            fallback_data = self._fallback_extract(raw_response)
            validated = self._validate_extraction(fallback_data)
            result = ExtractionResult(**validated)
            logger.info("Parsed extraction via fallback")
            return result
        except Exception as exc:
            raise LLMParseError(
                f"Failed to parse extraction response: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # JSON extraction
    # ------------------------------------------------------------------

    def _extract_json(self, text: str) -> Optional[Dict[str, Any]]:
        """Extract a JSON object from text.

        Tries fenced code blocks first, then bare ``{ ... }`` blocks.

        Args:
            text: Raw LLM output.

        Returns:
            Parsed dict, or ``None`` if no valid JSON found.
        """
        if not text:
            return None

        cleaned = self._clean_response(text)

        # Try fenced code block.
        match = _JSON_BLOCK_PATTERN.search(cleaned)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                logger.debug("Fenced JSON block found but invalid")

        # Try bare JSON.
        match = _BARE_JSON_PATTERN.search(cleaned)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                logger.debug("Bare JSON block found but invalid")

        # Last resort: try parsing the whole string.
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return None

    def _clean_response(self, text: str) -> str:
        """Remove markdown formatting and excess whitespace.

        Args:
            text: Raw LLM output.

        Returns:
            Cleaned text.
        """
        # Remove markdown bold/italic markers.
        text = re.sub(r"\*{1,3}(.*?)\*{1,3}", r"\1", text)
        # Normalise whitespace.
        text = text.strip()
        return text

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def _validate_classification(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and normalise classification data.

        Ensures category is valid, confidence in [0, 1], priority is
        valid, and sentiment is valid.  Missing fields get defaults.

        Args:
            data: Raw parsed dict from LLM.

        Returns:
            Normalised dict ready for ``ClassificationResult(**data)``.
        """
        result: Dict[str, Any] = {}

        # Category
        raw_cat = str(data.get("category", "Other")).strip()
        result["category"] = _CATEGORY_ALIASES.get(raw_cat.lower(), "Other")

        # Confidence
        try:
            conf = float(data.get("confidence", 0.5))
            result["confidence"] = max(0.0, min(1.0, conf))
        except (ValueError, TypeError):
            result["confidence"] = 0.5

        # Priority
        raw_pri = str(data.get("priority", "medium")).strip().lower()
        result["priority"] = raw_pri if raw_pri in _PRIORITY_VALUES else "medium"

        # Sentiment
        raw_sent = str(data.get("sentiment", "neutral")).strip().lower()
        result["sentiment"] = _SENTIMENT_ALIASES.get(raw_sent, "neutral")

        # Keywords
        kw = data.get("keywords", [])
        if isinstance(kw, list):
            result["keywords"] = [str(k) for k in kw[:10]]
        else:
            result["keywords"] = []

        # Product name
        result["product_name"] = data.get("product_name") or None

        # Summary
        result["summary"] = str(data.get("summary", "")) or ""

        return result

    def _validate_extraction(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and normalise extraction data.

        Args:
            data: Raw parsed dict from LLM.

        Returns:
            Normalised dict ready for ``ExtractionResult(**data)``.
        """
        result: Dict[str, Any] = {}

        result["product_name"] = data.get("product_name") or None

        result["issue_description"] = str(
            data.get("issue_description", "")
        )

        # Steps taken
        steps = data.get("steps_taken", [])
        if isinstance(steps, list):
            result["steps_taken"] = [str(s) for s in steps]
        else:
            result["steps_taken"] = []

        # Error messages
        errors = data.get("error_messages", [])
        if isinstance(errors, list):
            result["error_messages"] = [str(e) for e in errors]
        else:
            result["error_messages"] = []

        # Urgency
        raw_urg = str(data.get("urgency", "medium")).strip().lower()
        result["urgency"] = raw_urg if raw_urg in _URGENCY_VALUES else "medium"

        # Environment
        result["environment"] = data.get("environment") or None

        # Contact preference
        result["contact_preference"] = data.get("contact_preference") or None

        # Account identifier
        result["account_identifier"] = data.get("account_identifier") or None

        return result

    # ------------------------------------------------------------------
    # Regex fallback parsers
    # ------------------------------------------------------------------

    def _fallback_classify(self, text: str) -> Dict[str, Any]:
        """Regex-based fallback for classification parsing.

        Scans the raw text for key-value patterns and extracts what it can.

        Args:
            text: Raw LLM output.

        Returns:
            A dict with as many fields populated as possible.
        """
        data: Dict[str, Any] = {}

        # Category
        cat_match = re.search(
            r'"?category"?\s*[:=]\s*"?([^",}\n]+)"?',
            text,
            re.IGNORECASE,
        )
        if cat_match:
            data["category"] = cat_match.group(1).strip()

        # Confidence
        conf_match = re.search(
            r'"?confidence"?\s*[:=]\s*([0-9.]+)',
            text,
            re.IGNORECASE,
        )
        if conf_match:
            data["confidence"] = conf_match.group(1)

        # Priority
        pri_match = re.search(
            r'"?priority"?\s*[:=]\s*"?(\w+)"?',
            text,
            re.IGNORECASE,
        )
        if pri_match:
            data["priority"] = pri_match.group(1).strip()

        # Sentiment
        sent_match = re.search(
            r'"?sentiment"?\s*[:=]\s*"?(\w+)"?',
            text,
            re.IGNORECASE,
        )
        if sent_match:
            data["sentiment"] = sent_match.group(1).strip()

        # Summary
        sum_match = re.search(
            r'"?summary"?\s*[:=]\s*"([^"]+)"',
            text,
            re.IGNORECASE,
        )
        if sum_match:
            data["summary"] = sum_match.group(1).strip()

        # Keywords (try to find a list)
        kw_match = re.search(
            r'"?keywords"?\s*[:=]\s*\[([^\]]+)\]',
            text,
            re.IGNORECASE,
        )
        if kw_match:
            raw_kws = kw_match.group(1)
            data["keywords"] = [
                k.strip().strip('"').strip("'")
                for k in raw_kws.split(",")
            ]

        return data

    def _fallback_extract(self, text: str) -> Dict[str, Any]:
        """Regex-based fallback for extraction parsing.

        Args:
            text: Raw LLM output.

        Returns:
            A dict with as many fields populated as possible.
        """
        data: Dict[str, Any] = {}

        # Product name
        prod_match = re.search(
            r'"?product_name"?\s*[:=]\s*"([^"]*)"',
            text,
            re.IGNORECASE,
        )
        if prod_match:
            val = prod_match.group(1).strip()
            data["product_name"] = val if val.lower() != "null" else None

        # Issue description
        issue_match = re.search(
            r'"?issue_description"?\s*[:=]\s*"([^"]+)"',
            text,
            re.IGNORECASE,
        )
        if issue_match:
            data["issue_description"] = issue_match.group(1).strip()

        # Urgency
        urg_match = re.search(
            r'"?urgency"?\s*[:=]\s*"?(\w+)"?',
            text,
            re.IGNORECASE,
        )
        if urg_match:
            data["urgency"] = urg_match.group(1).strip()

        return data
