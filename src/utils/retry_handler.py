"""
Retry handler for Ollama API calls.

Uses tenacity for exponential backoff retries. Only used for LLM calls
since those can be flaky (model loading, timeouts, etc.).
"""

import logging
from typing import Callable, Optional, Tuple, Type

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

from src.utils.exceptions import LLMError, LLMTimeoutError

logger = logging.getLogger(__name__)


def llm_retry(
    max_attempts: int = 3,
    min_wait: float = 1.0,
    max_wait: float = 10.0,
    reraise: bool = True,
):
    """Decorator factory for retrying LLM calls with exponential backoff.

    Args:
        max_attempts: Maximum number of total attempts.
        min_wait: Minimum wait time in seconds between retries.
        max_wait: Maximum wait time in seconds between retries.
        reraise: Whether to reraise the last exception if all retries fail.

    Example::

        @llm_retry(max_attempts=3)
        def call_ollama():
            ...
    """
    return retry(
        retry=retry_if_exception_type((LLMError, LLMTimeoutError, ConnectionError, OSError)),
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=reraise,
    )
