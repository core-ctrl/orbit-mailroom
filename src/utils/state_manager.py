"""
State manager for tracking processed emails.

Persists a simple JSON dict of processed email IDs to disk so that
re-running the pipeline never double-processes an email.
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

from src.utils.logger import get_logger

logger = get_logger(__name__)


class StateManager:
    """Tracks processed/failed email IDs in a JSON file.

    Args:
        state_file: Path to the JSON state file.
    """

    def __init__(self, state_file: str = "data/processing_state.json") -> None:
        self._path = Path(state_file)
        self._state: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if self._path.exists():
            try:
                with open(self._path, "r", encoding="utf-8") as fh:
                    return json.load(fh)
            except (json.JSONDecodeError, OSError) as exc:
                logger.warning("Could not read state file: %s. Starting fresh.", exc)
        return {"processed": {}, "failed": {}}

    def _save(self) -> None:
        os.makedirs(self._path.parent, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as fh:
            json.dump(self._state, fh, indent=2, default=str)

    def is_processed(self, email_id: str) -> bool:
        """Return True if the email has already been successfully processed."""
        return email_id in self._state.get("processed", {})

    def mark_processed(self, email_id: str) -> None:
        """Mark an email as successfully processed."""
        self._state.setdefault("processed", {})[email_id] = {
            "timestamp": datetime.now().isoformat()
        }
        # Remove from failed if it was there
        self._state.get("failed", {}).pop(email_id, None)
        self._save()
        logger.debug("Marked processed: %s", email_id)

    def mark_failed(self, email_id: str, reason: str) -> None:
        """Mark an email as failed (it will be retried on next run)."""
        self._state.setdefault("failed", {})[email_id] = {
            "timestamp": datetime.now().isoformat(),
            "reason": reason,
        }
        self._save()
        logger.debug("Marked failed: %s — %s", email_id, reason)

    def get_failed(self) -> Dict[str, Any]:
        """Return all currently failed email IDs with their error reasons."""
        return dict(self._state.get("failed", {}))
