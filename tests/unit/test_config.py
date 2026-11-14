import pytest
from src.utils.config_loader import ConfigLoader

def test_config_loader(mock_config):
    assert mock_config is not None
    assert "app" in mock_config
    assert mock_config["app"]["name"] == "Open Support Desk"
    assert "business" in mock_config
    assert mock_config["business"]["name"] == "Acme Cloud"
    assert "safety" in mock_config
    assert mock_config["safety"]["auto_send"] is False  # Safe by default
