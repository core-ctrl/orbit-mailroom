"""
OpenAI & OpenAI-Compatible LLM Provider (Groq, vLLM, LM Studio, OpenRouter, OpenAI).
Includes rate-limit retry with exponential backoff and semaphore concurrency controls.
"""

from __future__ import annotations
import json
import re
import threading
import time
from typing import Any, Dict, Optional
import requests

from src.llm.base import BaseLLMProvider
from src.utils.logger import get_logger

logger = get_logger(__name__)

EXTRACTION_SYSTEM_PROMPT = """You are an expert customer support analyst.
Read the incoming email and extract the key information into a JSON object with EXACTLY these fields:
{
  "company_name": "company name or empty string",
  "contact": "sender person name or empty string",
  "requirement": "clear description of what the user needs or the technical problem",
  "product": "specific product or service name or empty string",
  "priority": "low | medium | high | critical",
  "email_type": "Sales Inquiry | Technical Issue | Billing | Product Inquiry | Junk / Spam | Other",
  "needs_solution": true/false (false for spam, automated newsletters, or simple thanks; true for technical or sales inquiries)
}
Output ONLY raw valid JSON."""

SOLUTION_SYSTEM_PROMPT = """You are a helpful customer support engineer.
Given the customer requirement and the reference documentation or catalog context, generate a professional, accurate solution (3-6 sentences).
Do not fabricate facts or URLs. If no relevant info exists in the context, politely state that the ticket will be escalated to human engineers."""


class OpenAICompatibleProvider(BaseLLMProvider):
    """Client for any OpenAI-compatible chat completion endpoint with retry & concurrency control."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.base_url = config.get("base_url", "https://api.openai.com/v1").rstrip("/")
        self.api_key = config.get("api_key", "")
        self.model = config.get("model", "gpt-4o-mini")
        self.temperature = float(config.get("temperature", 0.3))
        self.max_tokens = int(config.get("max_tokens", 2048))
        self.timeout = int(config.get("timeout", 60))

        self.max_concurrent_calls = int(config.get("max_concurrent_calls", 5))
        self.retry_attempts = int(config.get("retry_attempts", 3))
        self.retry_delay = float(config.get("retry_delay", 2.0))
        self.retry_backoff = float(config.get("retry_backoff", 2.0))
        self.rate_limit_rpm = int(config.get("rate_limit_rpm", 60))

        self._semaphore = threading.Semaphore(self.max_concurrent_calls)

        logger.info(
            "OpenAICompatibleProvider initialized: base_url=%s model=%s max_concurrent=%d",
            self.base_url,
            self.model,
            self.max_concurrent_calls,
        )

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _chat_completion_with_backoff(self, payload: Dict[str, Any]) -> str:
        """Execute chat completion with concurrency semaphore and exponential backoff retry."""
        url = f"{self.base_url}/chat/completions"
        delay = self.retry_delay
        last_exc: Optional[Exception] = None

        for attempt in range(1, self.retry_attempts + 1):
            try:
                with self._semaphore:
                    resp = requests.post(url, headers=self._headers(), json=payload, timeout=self.timeout)

                # Handle 429 Rate Limiting
                if resp.status_code == 429:
                    retry_header = resp.headers.get("Retry-After")
                    wait_time = float(retry_header) if retry_header and retry_header.isdigit() else delay
                    logger.warning(
                        "Rate limit (429) hit from %s. Backing off for %.2fs (attempt %d/%d)...",
                        self.base_url,
                        wait_time,
                        attempt,
                        self.retry_attempts,
                    )
                    time.sleep(wait_time)
                    delay *= self.retry_backoff
                    continue

                # Handle transient 5xx server errors
                if resp.status_code in (500, 502, 503, 504):
                    logger.warning(
                        "Server error (%d) from %s. Retrying in %.2fs (attempt %d/%d)...",
                        resp.status_code,
                        self.base_url,
                        delay,
                        attempt,
                        self.retry_attempts,
                    )
                    time.sleep(delay)
                    delay *= self.retry_backoff
                    continue

                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"]

            except requests.RequestException as exc:
                last_exc = exc
                logger.warning(
                    "Network error calling %s: %s (attempt %d/%d)",
                    self.base_url,
                    exc,
                    attempt,
                    self.retry_attempts,
                )
                if attempt < self.retry_attempts:
                    time.sleep(delay)
                    delay *= self.retry_backoff

        if last_exc:
            raise last_exc
        raise RuntimeError("Chat completion failed after maximum retry attempts.")

    def extract_requirement(self, email: Any) -> Dict[str, Any]:
        subject = getattr(email, "subject", "")
        body = getattr(email, "body", "")
        user_content = f"Subject: {subject}\n\nBody:\n{body}"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "temperature": self.temperature,
            "response_format": {"type": "json_object"} if "gpt" in self.model else None,
        }
        payload = {k: v for k, v in payload.items() if v is not None}

        try:
            content = self._chat_completion_with_backoff(payload)
            match = re.search(r"\{.*\}", content, re.DOTALL)
            parsed = json.loads(match.group(0) if match else content)
            if "needs_solution" not in parsed:
                parsed["needs_solution"] = parsed.get("email_type") not in ("Junk / Spam", "Other")
            return parsed
        except Exception as exc:
            logger.error("OpenAI-compatible extraction failed: %s", exc)
            return {
                "company_name": "",
                "contact": getattr(email, "sender", "Customer"),
                "requirement": subject,
                "product": "",
                "priority": "medium",
                "email_type": "Other",
                "needs_solution": True,
            }

    def generate_solution(self, extracted: Dict[str, Any], context: str) -> str:
        user_content = (
            f"Customer Requirement:\n{extracted.get('requirement', '')}\n\n"
            f"Company: {extracted.get('company_name', '')}\n\n"
            f"Reference Context:\n{context}"
        )

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SOLUTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        try:
            content = self._chat_completion_with_backoff(payload)
            return content.strip()
        except Exception as exc:
            logger.error("OpenAI-compatible solution generation failed: %s", exc)
            return "Our support team is reviewing your inquiry and will follow up shortly."

    def test_connection(self) -> bool:
        t0 = time.time()
        try:
            url = f"{self.base_url}/models"
            resp = requests.get(url, headers=self._headers(), timeout=10)
            latency_ms = (time.time() - t0) * 1000
            if resp.status_code == 200:
                logger.info("OpenAI-compatible health check OK (latency: %.1fms)", latency_ms)
                return True
            return False
        except Exception:
            return False

