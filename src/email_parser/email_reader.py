"""
Email reader for JSON sources in Open Support Desk.
"""

from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Dict, List

from src.email_parser.base import BaseEmailSource
from src.utils.logger import get_logger

logger = get_logger(__name__)


class EmailReader(BaseEmailSource):
    """Reads emails from a local JSON file (useful for offline tests and evaluation).

    Args:
        source_path: Path to the sample_emails.json file.
    """

    def __init__(self, source_path: str = "data/sample_emails.json") -> None:
        self._source_path = Path(source_path)

    def test_connection(self) -> bool:
        """Verify the JSON source file exists and is valid."""
        return self._source_path.exists()

    def read_emails(self) -> List[Dict[str, Any]]:
        """Read all emails from the configured JSON source file.

        Returns:
            List of raw email dicts.
        """
        if not self._source_path.exists():
            logger.error("Email source file not found: %s", self._source_path)
            raise FileNotFoundError(f"Source file not found: {self._source_path}")

        try:
            with open(self._source_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            logger.error("Failed to parse JSON emails: %s", exc)
            raise ValueError(f"Invalid JSON in {self._source_path}: {exc}") from exc

        if not isinstance(data, list):
            raise ValueError(f"Expected a list of emails, got {type(data).__name__}")

        logger.info("Read %d email(s) from %s", len(data), self._source_path)
        return data
