"""
Email Source Factory for Open Support Desk.
"""

from __future__ import annotations
from typing import Any, Dict
from src.email_parser.base import BaseEmailSource
from src.email_parser.email_reader import EmailReader
from src.email_parser.imap_reader import ImapEmailReader
from src.utils.logger import get_logger

logger = get_logger(__name__)


def get_email_source(config: Dict[str, Any]) -> BaseEmailSource:
    """Instantiate the configured email source.

    Args:
        config: Dict representing the 'email' configuration block.

    Returns:
        An instance of BaseEmailSource.
    """
    source_type = config.get("source", "json").lower()

    if source_type in ("imap", "gmail", "outlook"):
        logger.info("Using IMAP Email Source: server=%s port=%s", config.get("imap_server"), config.get("imap_port"))
        return ImapEmailReader(config)
    else:
        json_path = config.get("json_path", "data/sample_emails.json")
        logger.info("Using JSON Email Source: path=%s", json_path)
        return EmailReader(json_path)

