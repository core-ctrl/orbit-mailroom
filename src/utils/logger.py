"""
Logger setup for the AI Support Email Analysis System (MVP).
"""

import logging
import os
from pathlib import Path
from typing import Optional


def setup_logging(
    level: str = "INFO",
    log_file: Optional[str] = "logs/app.log",
) -> None:
    """Configure root logger with console and optional file handler.

    Args:
        level: Logging level string (e.g. 'INFO', 'DEBUG').
        log_file: Path to log file. Pass None to disable file logging.
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    handlers: list[logging.Handler] = [logging.StreamHandler()]

    if log_file:
        log_path = Path(log_file)
        os.makedirs(log_path.parent, exist_ok=True)
        handlers.append(logging.FileHandler(log_path, encoding="utf-8"))

    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
        force=True,
    )


def get_logger(name: str) -> logging.Logger:
    """Return a named logger.

    Args:
        name: Logger name (typically ``__name__``).

    Returns:
        A Python Logger instance.
    """
    return logging.getLogger(name)
