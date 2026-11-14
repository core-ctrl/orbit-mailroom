"""
Settings and Secrets Service for Orbit Mailroom.

Provides a unified single source of truth for application configuration:
- Strict separation of secrets (.env) and configuration (config.yaml)
- Secret masking everywhere (UI, logs, exports)
- Validation on save with human-readable error messages
- Atomic disk writes to prevent file corruption
"""

from __future__ import annotations
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import yaml
from dotenv import dotenv_values


SECRET_FIELD_PATHS = [
    ("ai", "api_key"),
    ("email", "password"),
    ("web", "password"),
]

SECRET_ENV_KEYS = {
    ("ai", "api_key"): "AI_API_KEY",
    ("email", "password"): "EMAIL_PASSWORD",
    ("web", "password"): "WEB_PASSWORD",
}

# Alternate legacy or provider-specific env keys for reading secrets
ALTERNATE_ENV_KEYS = {
    ("ai", "api_key"): ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY", "OLLAMA_API_KEY"],
    ("email", "password"): ["EMAIL_PASS", "SMTP_PASSWORD", "IMAP_PASSWORD"],
}


def mask_secret(value: Optional[str]) -> str:
    """Mask a sensitive string for safe display in UI or logs.
    
    Examples:
        - "sk-proj-1234567890abcdef" -> "sk-pro...cdef"
        - "password123" -> "pas...e123"
        - "abc" -> "••••"
        - "" -> ""
    """
    if not value:
        return ""
    val = str(value).strip()
    if not val:
        return ""
    if len(val) <= 4:
        return "••••"
    if len(val) <= 8:
        return f"{val[:1]}••••{val[-1:]}"
    if val.startswith("sk-"):
        return f"{val[:6]}...{val[-4:]}"
    return f"{val[:3]}...{val[-4:]}"


def is_masked(value: Optional[str]) -> bool:
    """Check if a string matches a masked secret representation."""
    if not value or not isinstance(value, str):
        return False
    val = value.strip()
    return "..." in val or "••••" in val


class SettingsService:
    """Single source of truth for reading and writing config and secrets."""

    def __init__(
        self,
        config_path: str = "config/config.yaml",
        env_path: Optional[str] = None,
    ) -> None:
        self.project_root = Path(__file__).resolve().parents[2]
        
        self.config_file = self._resolve_path(config_path)
        
        # Priority for .env: user supplied -> project_root/.env -> config/.env
        if env_path:
            self.env_file = self._resolve_path(env_path)
        else:
            root_env = self.project_root / ".env"
            config_env = self.project_root / "config" / ".env"
            self.env_file = root_env if root_env.exists() or not config_env.exists() else config_env

        self._config: Dict[str, Any] = {}
        self._secrets: Dict[Tuple[str, str], str] = {}
        self.load()

    def _resolve_path(self, path_str: str) -> Path:
        p = Path(path_str)
        if not p.is_absolute():
            p = self.project_root / p
        return p

    def load(self) -> Dict[str, Any]:
        """Load configuration from YAML and secrets from .env and environment variables."""
        # 1. Load config.yaml
        if self.config_file.exists():
            with open(self.config_file, "r", encoding="utf-8") as fh:
                self._config = yaml.safe_load(fh) or {}
        else:
            self._config = {}

        # 2. Load secrets from .env file
        env_secrets: Dict[str, str] = {}
        if self.env_file.exists():
            env_secrets = {k: v for k, v in dotenv_values(str(self.env_file)).items() if v is not None}

        # 3. Read secrets with fallbacks to system environment variables
        self._secrets.clear()
        for section, key in SECRET_FIELD_PATHS:
            env_var_name = SECRET_ENV_KEYS.get((section, key))
            secret_val: Optional[str] = None

            # First priority: actual OS environment variable (if explicitly set)
            if env_var_name and os.environ.get(env_var_name):
                secret_val = os.environ[env_var_name]

            # Second priority: .env file
            elif env_var_name and env_var_name in env_secrets:
                secret_val = env_secrets[env_var_name]

            # Third priority: alternate keys (e.g. OPENAI_API_KEY)
            else:
                for alt_key in ALTERNATE_ENV_KEYS.get((section, key), []):
                    if os.environ.get(alt_key):
                        secret_val = os.environ[alt_key]
                        break
                    if alt_key in env_secrets:
                        secret_val = env_secrets[alt_key]
                        break

            # Fallback: if previously present in yaml, migrate it out
            if not secret_val and section in self._config and key in self._config[section]:
                legacy_val = str(self._config[section].get(key, "")).strip()
                if legacy_val and not is_masked(legacy_val):
                    secret_val = legacy_val

            self._secrets[(section, key)] = secret_val or ""

        # Remove any plaintext secrets from in-memory config representation
        for section, key in SECRET_FIELD_PATHS:
            if section in self._config and key in self._config[section]:
                # Remove from yaml tree so config.yaml never writes secrets
                self._config[section][key] = ""

        return self.get_merged_config()

    def get_merged_config(self) -> Dict[str, Any]:
        """Return the complete config dict with unmasked secrets injected (for engine use)."""
        import copy
        merged = copy.deepcopy(self._config)
        for (section, key), secret_val in self._secrets.items():
            if section not in merged:
                merged[section] = {}
            merged[section][key] = secret_val
        return merged

    def get_masked_config(self) -> Dict[str, Any]:
        """Return config with all secrets masked (safe for UI rendering, logs, and exports)."""
        import copy
        masked = copy.deepcopy(self._config)
        for (section, key), secret_val in self._secrets.items():
            if section not in masked:
                masked[section] = {}
            masked[section][key] = mask_secret(secret_val)
        return masked

    def get_secret(self, section: str, key: str) -> str:
        """Retrieve a specific unmasked secret."""
        return self._secrets.get((section, key), "")

    def validate(self, config_data: Dict[str, Any]) -> List[str]:
        """Validate configuration parameters. Returns a list of human-readable errors."""
        errors: List[str] = []

        # Business validation
        biz = config_data.get("business", {})
        if not biz.get("name") or not str(biz.get("name")).strip():
            errors.append("Business name cannot be empty.")

        support_email = str(biz.get("support_email", "")).strip()
        if support_email and "@" not in support_email:
            errors.append("Business support email must be a valid email address containing '@'.")

        # Email connection validation
        email_cfg = config_data.get("email", {})
        for port_field, label in [("imap_port", "IMAP port"), ("smtp_port", "SMTP port")]:
            if port_field in email_cfg:
                try:
                    port = int(email_cfg[port_field])
                    if not (1 <= port <= 65535):
                        errors.append(f"{label} must be a number between 1 and 65535.")
                except (ValueError, TypeError):
                    errors.append(f"{label} must be a valid integer.")

        # AI settings validation
        ai_cfg = config_data.get("ai", {})
        if "temperature" in ai_cfg:
            try:
                temp = float(ai_cfg["temperature"])
                if not (0.0 <= temp <= 2.0):
                    errors.append("AI temperature must be between 0.0 and 2.0.")
            except (ValueError, TypeError):
                errors.append("AI temperature must be a valid number.")

        if "timeout" in ai_cfg:
            try:
                timeout = int(ai_cfg["timeout"])
                if timeout < 1:
                    errors.append("AI timeout must be at least 1 second.")
            except (ValueError, TypeError):
                errors.append("AI timeout must be a valid positive integer.")

        # Safety & Queue validation
        safety_cfg = config_data.get("safety", {})
        if "max_daily_sends" in safety_cfg:
            try:
                max_sends = int(safety_cfg["max_daily_sends"])
                if max_sends < 1:
                    errors.append("Safety maximum daily sends must be at least 1.")
            except (ValueError, TypeError):
                errors.append("Safety maximum daily sends must be a valid integer.")

        queue_cfg = config_data.get("queue", {})
        if "workers" in queue_cfg:
            try:
                workers = int(queue_cfg["workers"])
                if workers < 1 or workers > 32:
                    errors.append("Queue workers must be between 1 and 32.")
            except (ValueError, TypeError):
                errors.append("Queue workers must be a valid integer.")

        return errors

    def save_settings(
        self,
        new_config: Dict[str, Any],
        new_secrets: Optional[Dict[str, str]] = None,
    ) -> None:
        """Validate and atomically save settings and secrets.
        
        Args:
            new_config: Dictionary of updated configuration values.
            new_secrets: Optional dictionary mapping env keys (e.g. 'AI_API_KEY') to values.
        
        Raises:
            ValueError: If validation fails.
        """
        import copy

        # Validate first
        errors = self.validate(new_config)
        if errors:
            raise ValueError(f"Configuration validation failed: {'; '.join(errors)}")

        cleaned_config = copy.deepcopy(new_config)

        # Update secrets
        updated_secrets: Dict[str, str] = {}
        
        # 1. Inspect new_config for any secrets passed inline
        for section, key in SECRET_FIELD_PATHS:
            if section in cleaned_config and key in cleaned_config[section]:
                incoming_val = str(cleaned_config[section].pop(key)).strip()
                env_key = SECRET_ENV_KEYS.get((section, key), "")
                if incoming_val:
                    if is_masked(incoming_val):
                        # Masked value sent from UI: keep the existing secret!
                        updated_secrets[env_key] = self._secrets.get((section, key), "")
                    else:
                        updated_secrets[env_key] = incoming_val
                        self._secrets[(section, key)] = incoming_val
                elif (section, key) in self._secrets:
                    updated_secrets[env_key] = self._secrets[(section, key)]

        # 2. Inspect explicit new_secrets dictionary
        if new_secrets:
            for k, v in new_secrets.items():
                if v is not None:
                    v_str = str(v).strip()
                    if is_masked(v_str):
                        continue
                    updated_secrets[k] = v_str
                    # Map back to self._secrets
                    for sec_tuple, mapped_env_key in SECRET_ENV_KEYS.items():
                        if mapped_env_key == k:
                            self._secrets[sec_tuple] = v_str

        # Ensure no secrets are left in cleaned_config
        for section, key in SECRET_FIELD_PATHS:
            if section in cleaned_config and key in cleaned_config[section]:
                cleaned_config[section][key] = ""

        # 3. Atomically write config.yaml
        self._atomic_save_yaml(self.config_file, cleaned_config)
        self._config = cleaned_config

        # 4. Atomically write .env
        self._atomic_save_env(self.env_file, updated_secrets)

    def _atomic_save_yaml(self, path: Path, data: Dict[str, Any]) -> None:
        """Atomically write YAML file to prevent corruption."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".yaml.tmp")
        
        yaml_content = yaml.dump(data, default_flow_style=False, sort_keys=False, allow_unicode=True)
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(yaml_content)
            fh.flush()
            os.fsync(fh.fileno())

        os.replace(tmp_path, path)

    def _atomic_save_env(self, path: Path, secrets_to_write: Dict[str, str]) -> None:
        """Atomically update .env file, preserving unmanaged lines and comments."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".env.tmp")

        existing_lines: List[str] = []
        if path.exists():
            with open(path, "r", encoding="utf-8") as fh:
                existing_lines = fh.readlines()

        written_keys = set()
        new_lines: List[str] = []

        for line in existing_lines:
            stripped = line.strip()
            if stripped.startswith("#") or not stripped or "=" not in stripped:
                new_lines.append(line)
                continue

            key = stripped.split("=", 1)[0].strip()
            if key in secrets_to_write:
                new_lines.append(f"{key}={secrets_to_write[key]}\n")
                written_keys.add(key)
            else:
                new_lines.append(line)

        # Append any new keys that were not already in the file
        for k, v in secrets_to_write.items():
            if k not in written_keys and v:
                new_lines.append(f"{k}={v}\n")

        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.writelines(new_lines)
            fh.flush()
            os.fsync(fh.fileno())

        os.replace(tmp_path, path)

