"""
Unit tests for Step 1: Secure Config and Secrets Layer (SettingsService).
"""

import os
from pathlib import Path
import pytest
import yaml

from src.utils.settings_service import SettingsService, mask_secret, is_masked


@pytest.fixture
def temp_settings_env(tmp_path):
    """Provides isolated config.yaml and .env files for testing."""
    config_path = tmp_path / "config.yaml"
    env_path = tmp_path / ".env"

    initial_config = {
        "app": {"name": "Orbit Mailroom", "version": "1.1.0"},
        "business": {
            "name": "Acme Cloud",
            "support_email": "support@acme.com",
            "tone": "friendly",
        },
        "email": {
            "source": "json",
            "imap_port": 993,
            "smtp_port": 587,
            "username": "support@acme.com",
            "password": "",
        },
        "ai": {
            "provider": "ollama",
            "model": "llama3.2:1b",
            "temperature": 0.3,
            "timeout": 60,
            "api_key": "",
        },
        "queue": {"workers": 2},
        "safety": {"auto_send": False, "max_daily_sends": 50},
    }

    with open(config_path, "w", encoding="utf-8") as f:
        yaml.dump(initial_config, f)

    with open(env_path, "w", encoding="utf-8") as f:
        f.write("# Environment secrets\nEMAIL_PASSWORD=supersecret_mail_pass\nAI_API_KEY=sk-proj-1234567890abcdef\n")

    return str(config_path), str(env_path)


def test_mask_secret():
    assert mask_secret("") == ""
    assert mask_secret(None) == ""
    assert mask_secret("123") == "••••"
    assert mask_secret("secret12") == "s••••2"
    assert mask_secret("sk-proj-1234567890abcdef") == "sk-pro...cdef"
    assert is_masked("sk-pro...cdef") is True
    assert is_masked("••••") is True
    assert is_masked("plaintextpassword") is False


def test_settings_service_loads_and_separates_secrets(temp_settings_env):
    config_path, env_path = temp_settings_env
    service = SettingsService(config_path=config_path, env_path=env_path)

    # Merged config provides unmasked secrets to the backend engine
    merged = service.get_merged_config()
    assert merged["email"]["password"] == "supersecret_mail_pass"
    assert merged["ai"]["api_key"] == "sk-proj-1234567890abcdef"
    assert merged["business"]["name"] == "Acme Cloud"

    # Masked config masks secrets for UI / logs
    masked = service.get_masked_config()
    assert is_masked(masked["email"]["password"]) is True
    assert is_masked(masked["ai"]["api_key"]) is True
    assert "supersecret" not in masked["email"]["password"]
    assert "1234567890" not in masked["ai"]["api_key"]


def test_settings_service_atomic_save_and_secrets_isolation(temp_settings_env):
    config_path, env_path = temp_settings_env
    service = SettingsService(config_path=config_path, env_path=env_path)

    new_cfg = service.get_merged_config()
    new_cfg["business"]["name"] = "Starlight Systems"
    new_cfg["ai"]["api_key"] = "sk-new-super-secret-key-12345"
    new_cfg["email"]["password"] = "new_mail_password_99"

    service.save_settings(new_cfg)

    # 1. Verify secrets are written to .env
    with open(env_path, "r", encoding="utf-8") as f:
        env_content = f.read()
    assert "sk-new-super-secret-key-12345" in env_content
    assert "new_mail_password_99" in env_content

    # 2. Verify config.yaml NEVER contains secrets
    with open(config_path, "r", encoding="utf-8") as f:
        yaml_content = f.read()
    assert "sk-new-super-secret-key-12345" not in yaml_content
    assert "new_mail_password_99" not in yaml_content
    assert "Starlight Systems" in yaml_content

    # 3. Reload and ensure values are intact
    service2 = SettingsService(config_path=config_path, env_path=env_path)
    merged2 = service2.get_merged_config()
    assert merged2["business"]["name"] == "Starlight Systems"
    assert merged2["ai"]["api_key"] == "sk-new-super-secret-key-12345"
    assert merged2["email"]["password"] == "new_mail_password_99"


def test_settings_service_preserves_secrets_when_ui_sends_masked_value(temp_settings_env):
    config_path, env_path = temp_settings_env
    service = SettingsService(config_path=config_path, env_path=env_path)

    # Simulate UI submitting back the masked config
    ui_submission = service.get_masked_config()
    ui_submission["business"]["name"] = "Renamed Business"
    assert is_masked(ui_submission["ai"]["api_key"])

    service.save_settings(ui_submission)

    # Must preserve the original unmasked secret
    service2 = SettingsService(config_path=config_path, env_path=env_path)
    assert service2.get_merged_config()["ai"]["api_key"] == "sk-proj-1234567890abcdef"
    assert service2.get_merged_config()["business"]["name"] == "Renamed Business"


def test_settings_service_validation_errors(temp_settings_env):
    config_path, env_path = temp_settings_env
    service = SettingsService(config_path=config_path, env_path=env_path)

    invalid_cfg = service.get_merged_config()
    invalid_cfg["business"]["name"] = "  "  # empty
    invalid_cfg["email"]["imap_port"] = 999999  # invalid port
    invalid_cfg["ai"]["temperature"] = 3.5  # out of range
    invalid_cfg["queue"]["workers"] = 0  # invalid worker count

    errors = service.validate(invalid_cfg)
    assert any("Business name cannot be empty" in err for err in errors)
    assert any("IMAP port must be a number between 1 and 65535" in err for err in errors)
    assert any("AI temperature must be between 0.0 and 2.0" in err for err in errors)
    assert any("Queue workers must be between 1 and 32" in err for err in errors)

    with pytest.raises(ValueError) as exc_info:
        service.save_settings(invalid_cfg)
    assert "Configuration validation failed" in str(exc_info.value)


def test_gitignore_covers_env_files():
    project_root = Path(__file__).resolve().parents[2]
    gitignore_file = project_root / ".gitignore"
    assert gitignore_file.exists()

    with open(gitignore_file, "r", encoding="utf-8") as f:
        content = f.read()

    assert ".env" in content
    assert "config/.env" in content

