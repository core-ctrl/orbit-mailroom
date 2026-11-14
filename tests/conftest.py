import pytest
import os
import tempfile
from pathlib import Path
from src.utils.config_loader import ConfigLoader

@pytest.fixture
def mock_config():
    """Provides a loaded config dict for testing."""
    config_loader = ConfigLoader("config/config.yaml")
    return config_loader.config

@pytest.fixture
def temp_db_path():
    """Provides a temporary SQLite DB path."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    yield path
    if os.path.exists(path):
        os.remove(path)
