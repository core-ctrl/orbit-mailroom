"""
Config loader for the AI Support Email Analysis System (MVP).

Loads config/config.yaml and merges .env overrides.
"""

import os
from pathlib import Path
from typing import Any, Dict

import yaml
from dotenv import load_dotenv


class ConfigLoader:
    """Loads configuration from YAML file with optional .env override.

    Args:
        config_path: Path to config.yaml (relative to project root or absolute).
    """

    def __init__(self, config_path: str = "config/config.yaml") -> None:
        # Load .env if it exists
        env_path = Path("config/.env")
        if env_path.exists():
            load_dotenv(env_path)

        self.config = self._load_yaml(config_path)

    def _load_yaml(self, path: str) -> Dict[str, Any]:
        resolved = Path(path)
        if not resolved.is_absolute():
            # Try relative to project root (parent of src/)
            project_root = Path(__file__).resolve().parents[2]
            resolved = project_root / path

        if not resolved.exists():
            raise FileNotFoundError(f"Config file not found: {resolved}")

        with open(resolved, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}

        # Allow env vars to override nested YAML values via a simple lookup
        self._apply_env_overrides(data)
        return data

    def _apply_env_overrides(self, data: Dict[str, Any]) -> None:
        """Apply environment variable overrides to the config dictionary."""
        env_map = {
            "OLLAMA_BASE_URL": ("ollama", "base_url"),
            "OLLAMA_MODEL": ("ollama", "model"),
            "CHROMA_PERSIST_DIR": ("chroma", "persist_directory"),
            "EMAIL_ACCOUNT": ("email", "username"),
            "EMAIL_PASSWORD": ("email", "password"),
            "OLLAMA_API_KEY": ("ollama", "api_key"),
        }
        for env_key, config_path in env_map.items():
            value = os.environ.get(env_key)
            if value is not None:
                section, key = config_path
                if section in data:
                    data[section][key] = value
