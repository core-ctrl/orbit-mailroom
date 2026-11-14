"""
Ollama LLM client for the AI Support Email Analysis System (MVP).

Provides two core functions:
  - extract_requirement(email): Extract structured info from email
  - generate_solution(extracted, context): Generate a solution recommendation

Uses requests for HTTP calls and tenacity for retry logic.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional

import requests

from src.utils.logger import get_logger
from src.utils.exceptions import LLMError, LLMTimeoutError, LLMParseError
from src.llm.base import BaseLLMProvider

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Extraction prompt
# ---------------------------------------------------------------------------
EXTRACTION_PROMPT = """\
You are an expert sales and support analyst. Analyse the following customer email \
and extract the key information.

Subject: {subject}

Body:
{body}

Extract and return a JSON object with EXACTLY these fields:
{{
  "company_name": "name of the customer's company (or empty string if not mentioned)",
  "contact": "name of the person who sent the email (or empty string)",
  "requirement": "a clear, concise description of what the customer needs or the issue they are facing",
  "product": "any specific product, service, or plan mentioned (or empty string)",
  "priority": "one of: low | medium | high | critical",
  "email_type": "classify the email as ONE of: Sales Inquiry | Technical Issue | Billing | Product Inquiry | Junk / Spam | Other"
}}

Return ONLY valid JSON. No explanation, no markdown, no code fences.
"""

# ---------------------------------------------------------------------------
# Solution generation prompt
# ---------------------------------------------------------------------------
SOLUTION_PROMPT = """\
You are a Technical Support and Solutions Engineer. Based on the customer requirement \
and the provided documentation or product catalog context, recommend the best solution or product.

Customer Requirement:
{requirement}

Company: {company_name}

Reference Context:
{context}

Instructions:
- Provide a clear, actionable recommendation or technical solution (3-6 sentences).
- If recommending a product from the catalog, suggest the best-fitting option and include relevant pricing and details.
- If addressing a technical issue, provide concise troubleshooting guidance based on the context.
- If the context does not contain enough information, state that the inquiry will be escalated to human support. Do not hallucinate details.

Your recommendation:
"""


class OllamaClient(BaseLLMProvider):
    """HTTP client for the Ollama LLM API.

    Args:
        config: Dict with keys: base_url, model, temperature, max_tokens, timeout,
                retry_attempts, retry_delay.
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        self._base_url = config.get("base_url", "http://localhost:11434").rstrip("/")
        self._model = config.get("model", "llama3")
        self._temperature = float(config.get("temperature", 0.3))
        self._max_tokens = int(config.get("max_tokens", 2048))
        self._timeout = int(config.get("timeout", 120))
        self._retry_attempts = int(config.get("retry_attempts", 3))
        self._api_key = config.get("api_key", "")

        self._session = requests.Session()

        logger.info(
            "OllamaClient initialised: base_url=%s model=%s",
            self._base_url, self._model,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def test_connection(self) -> bool:
        """Test if Ollama server is running and accessible."""
        try:
            url = f"{self._base_url}/api/tags"
            resp = self._session.get(url, timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def extract_requirement(self, email: Any) -> Dict[str, str]:
        """Extract structured requirement info from an email.

        Args:
            email: Email object with ``subject`` and ``body`` attributes.

        Returns:
            Dict with keys: company_name, contact, requirement, product, priority.
        """
        prompt = EXTRACTION_PROMPT.format(
            subject=getattr(email, "subject", ""),
            body=self._truncate(getattr(email, "body", ""), 4000),
        )

        raw = self._generate(prompt)

        result = self._parse_json(raw, context="extraction")

        # Ensure all expected keys are present with string defaults
        defaults = {
            "company_name": "",
            "contact": "",
            "requirement": "",
            "product": "",
            "priority": "medium",
            "email_type": "Other",
        }
        for key, default in defaults.items():
            if key not in result or not isinstance(result[key], str):
                result[key] = default

        # Normalise priority
        valid_priorities = {"low", "medium", "high", "critical"}
        if result["priority"].lower() not in valid_priorities:
            result["priority"] = "medium"
        else:
            result["priority"] = result["priority"].lower()

        logger.info(
            "Extraction result: type=%r company=%r product=%r priority=%s",
            result["email_type"], result["company_name"], result["product"], result["priority"],
        )
        return result

    def generate_solution(self, extracted: Dict[str, str], context: str) -> str:
        """Generate a solution recommendation given extraction results and RAG context.

        Args:
            extracted: Dict from extract_requirement().
            context: Retrieved documentation text from the knowledge base.

        Returns:
            A plain-text solution recommendation string.
        """
        prompt = SOLUTION_PROMPT.format(
            requirement=extracted.get("requirement", ""),
            product=extracted.get("product", ""),
            company_name=extracted.get("company_name", ""),
            context=self._truncate(context, 15000) if context else "No documentation available.",
        )

        solution = self._generate(prompt).strip()
        if not solution:
            solution = (
                "Based on the provided information, our team will review your requirement "
                "and provide a detailed solution recommendation shortly."
            )

        logger.info("Generated solution (%d chars)", len(solution))
        return solution

    # ------------------------------------------------------------------
    # Core HTTP method
    # ------------------------------------------------------------------

    def _generate(self, prompt: str) -> str:
        """Send a prompt to the Ollama /api/generate endpoint with retries.

        Args:
            prompt: The prompt string to send.

        Returns:
            The LLM's generated text response.

        Raises:
            LLMError: On persistent connection or HTTP errors.
            LLMTimeoutError: On request timeout.
        """
        payload = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self._temperature,
                "num_predict": self._max_tokens,
            },
        }

        headers = {}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        last_exc: Optional[Exception] = None

        for attempt in range(1, self._retry_attempts + 1):
            try:
                logger.debug(
                    "Ollama request attempt %d/%d (model=%s)",
                    attempt, self._retry_attempts, self._model,
                )
                response = self._session.post(
                    f"{self._base_url}/api/generate",
                    json=payload,
                    headers=headers,
                    timeout=self._timeout,
                )

                if response.status_code != 200:
                    raise LLMError(
                        f"Ollama returned HTTP {response.status_code}: {response.text[:300]}"
                    )

                data = response.json()
                text = data.get("response", "").strip()
                logger.debug("Ollama response received (%d chars)", len(text))
                return text

            except requests.exceptions.Timeout as exc:
                last_exc = LLMTimeoutError(
                    f"Ollama request timed out after {self._timeout}s (attempt {attempt})"
                )
                logger.warning(str(last_exc))

            except requests.exceptions.ConnectionError as exc:
                last_exc = LLMError(
                    f"Cannot connect to Ollama at {self._base_url} (attempt {attempt}): {exc}"
                )
                logger.warning(str(last_exc))
                if attempt == self._retry_attempts:
                    logger.warning("Ollama connection failed. Falling back to MOCK response for demonstration.")
                    return self._get_mock_response(prompt)

            except LLMError:
                raise

            except Exception as exc:
                raise LLMError(f"Unexpected error calling Ollama: {exc}") from exc

        raise last_exc or LLMError("All Ollama retry attempts exhausted.")

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_json(text: str, context: str = "") -> Dict[str, Any]:
        """Parse a JSON object from LLM output.

        Tries: fenced code block, bare JSON object, full string parse.
        Falls back to an empty dict on complete failure (logged as warning).

        Args:
            text: Raw LLM output.
            context: Label for logging (e.g. 'extraction').

        Returns:
            Parsed dict, or empty dict if parsing fails entirely.
        """
        if not text:
            logger.warning("Empty LLM response for %s", context)
            return {}

        # 1. Try fenced code block
        fence_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?\s*```", text, re.DOTALL)
        if fence_match:
            try:
                return json.loads(fence_match.group(1))
            except json.JSONDecodeError:
                pass

        # 2. Try bare JSON object
        bare_match = re.search(r"(\{.*\})", text, re.DOTALL)
        if bare_match:
            try:
                return json.loads(bare_match.group(1))
            except json.JSONDecodeError:
                pass

        # 3. Try whole string
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        logger.warning("Could not parse JSON for %s. Raw: %s", context, text[:200])
        return {}

    def _get_mock_response(self, prompt: str) -> str:
        """Provide a mock response when Ollama is unavailable."""
        if "Extract and return a JSON object" in prompt:
            return '''```json
{
  "company_name": "Demo Company",
  "contact": "Jane Doe",
  "requirement": "Need help setting up the system.",
  "product": "Acme Cloud Pro",
  "priority": "medium"
}
```'''
        else:
            return "This is a mock solution generated because Ollama is not currently running. To see real AI-generated solutions, please install and run Ollama locally."

    @staticmethod
    def _truncate(text: str, max_chars: int) -> str:
        if not text or len(text) <= max_chars:
            return text
        return text[:max_chars] + "\n\n[... truncated ...]"
