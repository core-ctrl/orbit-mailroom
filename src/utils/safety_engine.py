"""
Safety, Privacy, and Guardrail Engine for Open Support Desk.
"""

from __future__ import annotations
import re
from typing import Any, Dict, List, Tuple


class SafetyEngine:
    """Provides PII redaction, loop prevention, and sensitive inquiry escalation."""

    DEFAULT_ESCALATE_KEYWORDS = [
        "lawsuit", "legal", "attorney", "court", "subpoena",
        "chargeback", "refund", "stolen", "fraud",
        "breach", "vulnerability", "exploit", "cve", "hacked",
        "unacceptable", "furious", "cancel my subscription",
    ]

    # Regex patterns for PII
    EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,7}\b')
    PHONE_PATTERN = re.compile(r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b')
    CREDIT_CARD_PATTERN = re.compile(r'\b(?:\d{4}[-\s]?){3}\d{4}\b')

    def __init__(self, config: Dict[str, Any] | None = None) -> None:
        cfg = config or {}
        self.enabled_pii = cfg.get("pii_redaction", True)
        self.escalate_keywords = cfg.get("escalate_keywords") or self.DEFAULT_ESCALATE_KEYWORDS
        self.confidence_threshold = float(cfg.get("confidence_threshold", 0.70))

    def redact_pii(self, text: str) -> str:
        """Redact sensitive personally identifiable information (emails, phones, card numbers)."""
        if not self.enabled_pii or not text:
            return text

        redacted = self.CREDIT_CARD_PATTERN.sub("[REDACTED_CARD]", text)
        redacted = self.PHONE_PATTERN.sub("[REDACTED_PHONE]", redacted)
        # We redact email bodies but protect the domain if needed
        redacted = self.EMAIL_PATTERN.sub("[REDACTED_EMAIL]", redacted)
        return redacted

    def check_escalation(self, subject: str, body: str, priority: str = "medium") -> Tuple[bool, str]:
        """Check if an email should be escalated to human agents immediately.

        Returns:
            (is_escalated, reason)
        """
        combined = f"{subject} {body}".lower()

        for kw in self.escalate_keywords:
            if kw.lower() in combined:
                return True, f"Contains sensitive keyword: '{kw}'"

        if priority.lower() == "critical":
            return True, "Ticket flagged as Critical priority"

        return False, ""

    def is_loop_or_bot(self, headers: Dict[str, str], sender: str) -> bool:
        """Check if email originated from an auto-responder, mailing list, or bot to prevent loops."""
        sender_lower = sender.lower()
        if any(b in sender_lower for b in ["mailer-daemon", "noreply", "no-reply", "donotreply", "postmaster"]):
            return True

        auto_submitted = headers.get("Auto-Submitted", "").lower()
        if auto_submitted and auto_submitted != "no":
            return True

        precedence = headers.get("Precedence", "").lower()
        if precedence in ("bulk", "list", "junk", "auto_reply"):
            return True

        if headers.get("X-Autoreply") or headers.get("X-Autorespond"):
            return True

        return False

