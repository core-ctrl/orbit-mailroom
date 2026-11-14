"""
Email Sender Factory for Open Support Desk.
"""

from __future__ import annotations
from typing import Any, Dict
from src.response.base import BaseEmailSender
from src.response.email_sender import EmailSender
from src.response.draft_sender import DraftOnlyEmailSender
from src.utils.logger import get_logger

logger = get_logger(__name__)


def get_email_sender(email_config: Dict[str, Any], safety_config: Dict[str, Any] | None = None) -> BaseEmailSender:
    """Instantiate the email sender based on safety controls and configuration.

    Args:
        email_config: Dict with SMTP settings.
        safety_config: Dict with safety settings (auto_send flag).

    Returns:
        An instance of BaseEmailSender.
    """
    safety = safety_config or {}
    auto_send = safety.get("auto_send", False)

    # Safe by default: if auto_send is False, always return DraftOnlyEmailSender
    if not auto_send:
        logger.info("Auto-send disabled: Using DraftOnlyEmailSender (Safe by default).")
        return DraftOnlyEmailSender()

    logger.info("Auto-send enabled: Using SMTP EmailSender.")
    return EmailSender(email_config, safety_config=safety)

