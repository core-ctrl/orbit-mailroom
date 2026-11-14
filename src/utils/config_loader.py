"""
Config loader for Orbit Mailroom.

Wraps SettingsService to provide backward-compatible config dictionary access
while maintaining a single source of truth for settings and secrets.
"""

from __future__ import annotations
from typing import Any, Dict
from src.utils.settings_service import SettingsService


class ConfigLoader:
    """Loads configuration with secrets merged from .env and environment variables.

    Args:
        config_path: Path to config.yaml (relative to project root or absolute).
    """

    def __init__(self, config_path: str = "config/config.yaml") -> None:
        self.service = SettingsService(config_path=config_path)
        self.config: Dict[str, Any] = self.service.get_merged_config()

    def reload(self) -> Dict[str, Any]:
        """Reload configuration from disk."""
        self.service.load()
        self.config = self.service.get_merged_config()
        return self.config
