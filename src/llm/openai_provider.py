"""
OpenAI & OpenAI-Compatible LLM Provider (Groq, vLLM, LM Studio, OpenRouter, OpenAI).
"""

from __future__ import annotations
import json
import re
from typing import Any, Dict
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
  "email_type": "Sales Inquiry | Technical Issue | Billing | Product Inquiry | Junk / Spam | Other"
}
Output ONLY raw JSON."""

SOLUTION_SYSTEM_PROMPT = """You are a helpful customer support engineer.
Given the customer requirement and the reference documentation or catalog context, generate a professional, accurate solution (3-6 sentences).
Do not fabricate facts or URLs. If no relevant info exists in the context, politely state that the ticket will be escalated to human engineers."""


class OpenAICompatibleProvider(BaseLLMProvider):
    """Client for any OpenAI-compatible chat completion endpoint."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.base_url = config.get("base_url", "https://api.openai.com/v1").rstrip("/")
        self.api_key = config.get("api_key", "")
        self.model = config.get("model", "gpt-4o-mini")
        self.temperature = float(config.get("temperature", 0.3))
        self.max_tokens = int(config.get("max_tokens", 2048))
        self.timeout = int(config.get("timeout", 60))

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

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
        # Filter None values
        payload = {k: v for k, v in payload.items() if v is not None}

        try:
            url = f"{self.base_url}/chat/completions"
            resp = requests.post(url, headers=self._headers(), json=payload, timeout=self.timeout)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            
            # Extract JSON from markdown fences if returned
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                return json.loads(match.group(0))
            return json.loads(content)
        except Exception as exc:
            logger.error("OpenAI-compatible extraction failed: %s", exc)
            return {
                "company_name": "",
                "contact": getattr(email, "sender", "Customer"),
                "requirement": subject,
                "product": "",
                "priority": "medium",
                "email_type": "Other",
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
            url = f"{self.base_url}/chat/completions"
            resp = requests.post(url, headers=self._headers(), json=payload, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            logger.error("OpenAI-compatible solution generation failed: %s", exc)
            return "Our support team is reviewing your inquiry and will follow up shortly."

    def test_connection(self) -> bool:
        try:
            url = f"{self.base_url}/models"
            resp = requests.get(url, headers=self._headers(), timeout=10)
            return resp.status_code == 200
        except Exception:
            return False
