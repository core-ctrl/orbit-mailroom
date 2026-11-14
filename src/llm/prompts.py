"""Prompt templates and builder for the AI Support Email Analysis System.

Provides carefully crafted prompt templates for LLM-based email
classification, information extraction, response generation, and solution
recommendation.  Each template uses Python f-strings for variable
interpolation.

Usage::

    builder = PromptBuilder()
    prompt = builder.build_classification_prompt(subject, body)
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.utils.logger import get_logger

logger = get_logger(__name__)

# ======================================================================
# PROMPT TEMPLATES
# ======================================================================

CLASSIFICATION_PROMPT: str = """You are an expert email support analyst. Classify the following customer support email and return a structured JSON response.

## Email
**Subject:** {subject}
**Body:**
{body}

## Instructions
Analyse the email above and produce a JSON object with the following fields:
- "category": one of ["Technical Support", "Product Inquiry", "Complaint", "Billing", "Feature Request", "General", "Spam", "Other"]
- "confidence": float between 0.0 and 1.0 indicating your confidence in the classification
- "priority": one of ["low", "medium", "high", "critical"]
- "sentiment": one of ["positive", "neutral", "negative"]
- "keywords": list of up to 5 relevant keywords from the email
- "product_name": the product or service mentioned (null if none)
- "summary": a 1-2 sentence summary of the email's intent

## Few-Shot Examples

### Example 1
**Subject:** Cannot login to dashboard after password reset
**Body:** Hi Support, I reset my password yesterday but now I'm getting a "403 Forbidden" error when I try to access the analytics dashboard. I've tried clearing cookies and using a different browser. This is blocking my team's weekly report. Please help urgently.

```json
{{
  "category": "Technical Support",
  "confidence": 0.95,
  "priority": "high",
  "sentiment": "negative",
  "keywords": ["login", "password reset", "403 error", "dashboard", "analytics"],
  "product_name": "Analytics Dashboard",
  "summary": "Customer unable to access analytics dashboard after password reset, receiving 403 Forbidden error. Issue is blocking team reports."
}}
```

### Example 2
**Subject:** Interested in Enterprise Plan pricing
**Body:** Hello, We are a mid-size company with about 200 employees and we're interested in upgrading from the Pro plan to the Enterprise plan. Could you send us pricing details and information about volume discounts? Also, do you offer annual billing? Thanks, Sarah

```json
{{
  "category": "Product Inquiry",
  "confidence": 0.92,
  "priority": "medium",
  "sentiment": "positive",
  "keywords": ["enterprise plan", "pricing", "upgrade", "volume discount", "annual billing"],
  "product_name": "Enterprise Plan",
  "summary": "Potential customer inquiring about Enterprise plan pricing, volume discounts, and annual billing options for a 200-employee company."
}}
```

## Your Response
Return ONLY valid JSON, no additional text or markdown formatting:
"""


EXTRACTION_PROMPT: str = """You are an expert at extracting structured information from customer support emails. Analyse the following email and extract key details.

## Email
**Subject:** {subject}
**Body:**
{body}

## Instructions
Extract the following information and return a JSON object:
- "product_name": the product or service mentioned (null if unclear)
- "issue_description": a clear, concise description of the issue or request
- "steps_taken": list of steps the customer has already tried (empty list if none mentioned)
- "error_messages": list of any error messages or codes mentioned (empty list if none)
- "urgency": one of ["low", "medium", "high", "critical"] based on language cues and business impact
- "environment": any technical environment details mentioned (OS, browser, version, etc.) as a string (null if none)
- "contact_preference": preferred contact method if mentioned (null if not specified)
- "account_identifier": any account ID, email, or username mentioned (null if none)

Return ONLY valid JSON, no additional text or markdown formatting:
"""


RESPONSE_GENERATION_PROMPT: str = """You are a professional customer support agent. Generate a helpful and empathetic email response based on the following context.

## Original Email
**Subject:** {subject}
**Body:**
{body}

## Classification
- Category: {category}
- Priority: {priority}
- Sentiment: {sentiment}

## Context / Knowledge Base
{context_docs}

## Tone Guidelines
- Tone: {tone}
- Be empathetic and acknowledge the customer's situation
- Provide clear, actionable steps
- If the issue requires escalation, mention that the case has been escalated
- Include a professional greeting and closing

## Response Format
Write a complete email response with:
1. Professional greeting
2. Acknowledgement of the issue
3. Solution steps or next actions
4. Offer for further assistance
5. Professional closing

Generate the response:
"""


SOLUTION_RECOMMENDATION_PROMPT: str = """You are a technical support expert. Based on the following issue and available documentation, recommend the most relevant solutions.

## Issue Description
{issue}

## Available Documentation
{docs}

## Instructions
Analyse the issue and recommend solutions. Return a JSON object with:
- "recommended_solutions": a list of objects, each containing:
  - "title": short descriptive title
  - "description": detailed step-by-step solution
  - "confidence": float 0.0-1.0 indicating relevance
  - "source": reference to the documentation source (null if general knowledge)
- "escalation_needed": boolean indicating if the issue likely needs human escalation
- "additional_info_needed": list of any additional information that would help resolve the issue

Prioritise solutions by relevance. Return ONLY valid JSON:
"""


# ======================================================================
# PromptBuilder class
# ======================================================================


class PromptBuilder:
    """Builds formatted prompt strings for LLM consumption.

    Encapsulates prompt template interpolation and optional customisation.
    All ``build_*`` methods return a ready-to-send prompt string.
    """

    def __init__(self) -> None:
        logger.debug("PromptBuilder initialised")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build_classification_prompt(self, subject: str, body: str) -> str:
        """Build a classification prompt for the given email.

        Args:
            subject: Email subject line.
            body: Email body text (plain-text, already cleaned).

        Returns:
            The fully interpolated prompt string.
        """
        # Truncate very long bodies to avoid exceeding context limits.
        truncated_body = self._truncate(body, max_chars=4000)

        prompt = CLASSIFICATION_PROMPT.format(
            subject=self._sanitise(subject),
            body=self._sanitise(truncated_body),
        )
        logger.debug(
            "Built classification prompt (len=%d)", len(prompt)
        )
        return prompt

    def build_extraction_prompt(self, subject: str, body: str) -> str:
        """Build an extraction prompt for the given email.

        Args:
            subject: Email subject line.
            body: Email body text.

        Returns:
            The fully interpolated prompt string.
        """
        truncated_body = self._truncate(body, max_chars=4000)

        prompt = EXTRACTION_PROMPT.format(
            subject=self._sanitise(subject),
            body=self._sanitise(truncated_body),
        )
        logger.debug("Built extraction prompt (len=%d)", len(prompt))
        return prompt

    def build_response_prompt(
        self,
        original_email: str,
        classification: Dict[str, str],
        context_docs: str = "",
        tone: str = "professional and empathetic",
    ) -> str:
        """Build a response-generation prompt.

        Args:
            original_email: The original email text (subject + body combined,
                or just body).
            classification: Dict with ``category``, ``priority``, and
                ``sentiment`` keys.
            context_docs: Relevant knowledge-base excerpts concatenated as
                a single string.  Empty string if none available.
            tone: Desired response tone.

        Returns:
            The fully interpolated prompt string.
        """
        # Parse subject/body from the original email if combined.
        subject, body = self._split_subject_body(original_email)

        docs_text = context_docs if context_docs else "No relevant documentation available."

        prompt = RESPONSE_GENERATION_PROMPT.format(
            subject=self._sanitise(subject),
            body=self._sanitise(self._truncate(body, max_chars=3000)),
            category=classification.get("category", "General"),
            priority=classification.get("priority", "medium"),
            sentiment=classification.get("sentiment", "neutral"),
            context_docs=docs_text,
            tone=tone,
        )
        logger.debug("Built response prompt (len=%d)", len(prompt))
        return prompt

    def build_solution_prompt(
        self,
        issue: str,
        docs: str = "",
    ) -> str:
        """Build a solution-recommendation prompt.

        Args:
            issue: Description of the customer issue.
            docs: Relevant documentation text. Empty string if none.

        Returns:
            The fully interpolated prompt string.
        """
        docs_text = docs if docs else "No specific documentation available. Use general knowledge."

        prompt = SOLUTION_RECOMMENDATION_PROMPT.format(
            issue=self._sanitise(self._truncate(issue, max_chars=3000)),
            docs=docs_text,
        )
        logger.debug("Built solution prompt (len=%d)", len(prompt))
        return prompt

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _sanitise(text: str) -> str:
        """Basic sanitisation to prevent prompt injection.

        Strips leading/trailing whitespace and replaces sequences that could
        be interpreted as instruction delimiters.

        Args:
            text: Raw input text.

        Returns:
            Sanitised text.
        """
        if not text:
            return ""
        # Remove potential prompt-injection delimiters.
        text = text.replace("```", "")
        return text.strip()

    @staticmethod
    def _truncate(text: str, max_chars: int = 4000) -> str:
        """Truncate text to a maximum character length.

        Adds a truncation notice when the text is shortened.

        Args:
            text: Input text.
            max_chars: Maximum allowed characters.

        Returns:
            Possibly truncated text.
        """
        if not text or len(text) <= max_chars:
            return text
        return text[:max_chars] + "\n\n[... content truncated for length ...]"

    @staticmethod
    def _split_subject_body(text: str) -> tuple[str, str]:
        """Best-effort split of a combined subject+body string.

        Looks for a ``Subject:`` prefix line; if not found, treats the
        first line as the subject.

        Args:
            text: Combined text.

        Returns:
            ``(subject, body)`` tuple.
        """
        lines = text.strip().splitlines()
        if not lines:
            return "", ""

        first_line = lines[0].strip()
        if first_line.lower().startswith("subject:"):
            subject = first_line[len("subject:"):].strip()
            body = "\n".join(lines[1:]).strip()
        else:
            subject = first_line
            body = "\n".join(lines[1:]).strip() if len(lines) > 1 else first_line

        return subject, body
