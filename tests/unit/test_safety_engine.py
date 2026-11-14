import pytest
from src.utils.safety_engine import SafetyEngine


def test_pii_redaction_removes_sensitive_data():
    engine = SafetyEngine({"pii_redaction": True})
    raw_text = "Please contact me at john.doe@example.com or call 555-123-4567. Card: 4111 2222 3333 4444."
    redacted = engine.redact_pii(raw_text)

    assert "john.doe@example.com" not in redacted
    assert "555-123-4567" not in redacted
    assert "4111 2222 3333 4444" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_CARD]" in redacted


def test_escalation_detection_on_sensitive_keywords():
    engine = SafetyEngine()

    # Normal ticket
    is_esc, _ = engine.check_escalation("API token question", "How do I configure my bearer token?")
    assert is_esc is False

    # Legal threat ticket
    is_esc, reason = engine.check_escalation("Breach of contract", "We are consulting our attorney and filing a lawsuit.")
    assert is_esc is True
    assert "lawsuit" in reason or "attorney" in reason

    # Security vulnerability ticket
    is_esc, reason = engine.check_escalation("Security vulnerability report", "Found CVE remote execution exploit.")
    assert is_esc is True
    assert "vulnerability" in reason or "exploit" in reason


def test_loop_and_bot_detection():
    engine = SafetyEngine()

    assert engine.is_loop_or_bot({}, "noreply@marketing.domain.com") is True
    assert engine.is_loop_or_bot({}, "mailer-daemon@googlemail.com") is True
    assert engine.is_loop_or_bot({"Auto-Submitted": "auto-generated"}, "system@domain.com") is True
    assert engine.is_loop_or_bot({"Precedence": "bulk"}, "newsletter@domain.com") is True

    # Real human sender
    assert engine.is_loop_or_bot({}, "sarah@clientcorp.io") is False

