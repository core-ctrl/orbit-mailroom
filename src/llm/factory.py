"""
LLM Provider Factory for Open Support Desk.
"""

from __future__ import annotations
from typing import Any, Dict
from src.llm.base import BaseLLMProvider
from src.llm.ollama_client import OllamaClient
from src.llm.openai_provider import OpenAICompatibleProvider
from src.llm.mock_provider import MockLLMProvider
from src.utils.logger import get_logger

logger = get_logger(__name__)


def get_llm_provider(config: Dict[str, Any]) -> BaseLLMProvider:
    """Instantiate the configured AI / LLM provider.

    Args:
        config: Dict representing the 'ai' or 'ollama' configuration block.

    Returns:
        An instance of BaseLLMProvider.
    """
    provider_name = config.get("provider", "ollama").lower()

    if provider_name in ("mock", "test", "fake"):
        logger.info("Using Mock LLM Provider (Offline / Deterministic)")
        return MockLLMProvider(config)
    elif provider_name in ("openai", "groq", "openrouter", "vllm", "lmstudio"):
        logger.info("Using OpenAI-Compatible Provider: model=%s base_url=%s", config.get("model"), config.get("base_url"))
        return OpenAICompatibleProvider(config)
    elif provider_name == "ollama":
        logger.info("Using Ollama Local LLM Provider: model=%s base_url=%s", config.get("model"), config.get("base_url"))
        return OllamaClient(config)
    else:
        logger.warning("Unknown AI provider '%s'. Falling back to Ollama.", provider_name)
        return OllamaClient(config)

